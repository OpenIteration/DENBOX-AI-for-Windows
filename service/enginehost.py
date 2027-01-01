"""Joins the events (events.py) and the repairs (mend.py) of the built-in engine to the app (docs/ENGINE_EVENTS.md): what studio.py saw goes in, and the functions that mend.py needs are here.

studio.py calls begin(globals()) once, and then one short function at each place where something happens. Without triggers.json, and in safe mode, begin() gives an Off: every call does nothing and the
app works as it did before. Everything here works with the live names of studio.py (self.g), so nothing is kept twice.

Rules of this file. The engine never chooses a model: what is asked again goes the way that “Regenerate” and “Continue” go. By itself it asks only a model that DENBOX runs on this Mac, and only the newest
message of a chat. After the breaker of health.py says DEGRADED nothing is asked again by itself. The Stop of the person is looked at on the main thread right before anything begins, so it always wins.
There is no loop here: one timer, at most once a second, and only while something is open."""
import collections, contextlib, ctypes, functools, hashlib, json, os, pathlib, re, runpy, shutil, sqlite3, statistics, struct, subprocess, sys, threading, time, traceback, types, zipfile

HERE = pathlib.Path(__file__).resolve().parent
WENT = dict(mended=': put right', told=': you were told', asks=': you were asked', failed=': it could not be put right', unknown=': whether it was done is not known')
CONTINUE = 'Continue exactly where your last answer stopped. Do not repeat what you already wrote.'   # as the button of the page
ENDED = 'The AI model was ended, because it did not get any further.'                                 # stands for an answer without a word, until the new one takes its place
SAID = dict(unsaved=('mended',))   # the app says this already where it happens
PLACES = dict(models='model', agent='tools', dev='files', knowledge='files', ask='chat', load='chat', select='chat', new='chat')
# Whether an answer stands on the page: how many letters of it are drawn, whether it is the finished one (only below that are buttons), and which chat the page shows. It changes nothing.
LOOK = "(()=>{let s=document.getElementById('t%d'),a=s&&s.querySelector('.assistant');return JSON.stringify({page:typeof receive==='function',room:typeof current==='undefined'?null:current,there:!!s,done:!!(s&&s.querySelector('.tools')),chars:a?a.textContent.trim().length:0})})()"


BLANK = dict(state='unknown', why=None, model=None, bytes=None, memory=None, context=None, deep=None, revision=None)


def parts(engine):
    """Where each part adds what it knows for the page: view and made (Learn.page in enginelearn.py lays them together, whoever comes first)."""
    if not hasattr(engine, 'parts'): engine.parts = dict(view=[], made=[])
    return engine.parts


class Off:
    """Nothing is joined."""
    def __init__(self, why=''): self.why = why
    def __getattr__(self, name): return lambda *a, **k: None
    def page(self, engine, wrong): parts(engine)['view'].append(lambda: dict(engine=dict(BLANK, state='off', why=self.why)))


def leftover(path='history.db'):
    """What was still open when the app ended: read before the history is opened, because opening it closes these answers. Only read; when that is not possible, nothing is known and nothing is said."""
    out = dict(answers=[], tasks=[])
    with contextlib.suppress(sqlite3.Error, OSError):
        if not pathlib.Path(path).is_file(): return out
        db = sqlite3.connect('file:%s?mode=ro' % path, uri=True, timeout=1)
        try:
            for i, room, chars, project, local in db.execute("select t.id,t.room,coalesce(length(t.partial),0),r.project,r.local from turns t join rooms r on r.id=t.room where t.response is null and t.active=1 and t.kind='' and r.temp=0 and r.trashed=0"):
                out['answers'].append(dict(turn=i, room=room, chars=chars, case=(project or '').startswith('Case: ') or 'case' in (local or '')))
            for i, room, project, local in db.execute("select t.id,t.room,r.project,r.local from turns t join rooms r on r.id=t.room where t.id>(select max(id) from turns)-5 and trim(t.response)='' and coalesce(t.files,'') in ('','[]') and t.active=1 and t.kind='' and r.temp=0 and r.trashed=0"):   # an answer without a word: the app ended before anybody could say so. Only among the newest five messages, so nothing old comes up
                out['answers'].append(dict(turn=i, room=room, chars=0, case=(project or '').startswith('Case: ') or 'case' in (local or '')))
            out['tasks'] = [i for i, in db.execute("select id from agent_runs where state='running' and mode<>'Chat'")]
        finally: db.close()
    return out


def begin(g, left=None, path=None):
    """The joined engine, or an Off."""
    if g['boot']['safe']: return Off('DENBOX AI is in safe mode, so nothing is watched and nothing is repaired by itself.')
    if not pathlib.Path(path or HERE / 'triggers.json').is_file(): return Off('The list of its rules is not in this copy of DENBOX AI.')
    return Care(g, left or dict(answers=[], tasks=[]), path)


# ------------------------------------------------------------------ whether a program still works
class Pulse:
    """Processor time, graphics time and bytes from the disk of a group of programs, as macOS counts them. Only looked at while an answer is silent."""
    def __init__(self):
        self.lib = None
        with contextlib.suppress(OSError, AttributeError):
            self.lib = ctypes.CDLL('/usr/lib/libproc.dylib'); self.lib.proc_listpgrppids; self.lib.proc_pid_rusage

    def pids(self, group):
        got = (ctypes.c_int * 512)(); n = self.lib.proc_listpgrppids(group, got, ctypes.sizeof(got))
        return [p for p in got[:max(0, n)] if p > 0]

    def read(self, group):
        """(seconds of the processor, seconds of the graphics chip, bytes), each None if it cannot be read."""
        cpu = disk = gpu = None; pids = []
        if self.lib:
            with contextlib.suppress(OSError, ValueError, struct.error):
                pids = self.pids(group)
                for p in pids:
                    raw = ctypes.create_string_buffer(512)
                    if self.lib.proc_pid_rusage(p, 2, raw): continue   # it has just ended
                    v = struct.unpack_from('<18Q', raw.raw, 16); cpu = (cpu or 0) + self.seconds(v[0] + v[1]); disk = (disk or 0) + v[16] + v[17]   # rusage_info_v2
        if pids:
            with contextlib.suppress(OSError, subprocess.SubprocessError):
                r = subprocess.run(['/usr/sbin/ioreg', '-r', '-c', 'AGXDeviceUserClient', '-d', '1'], capture_output=True, text=True, timeout=5)
                if r.returncode == 0 and 'IOUserClientCreator' in r.stdout:
                    gpu = sum(int(n) for part in r.stdout.split('+-o ') if (who := re.search(r'"IOUserClientCreator" = "pid (\d+),', part)) and int(who[1]) in pids for n in re.findall(r'"accumulatedGPUTime"=(\d+)', part)) / 1e9
        return cpu, gpu, disk

    def seconds(self, ticks):
        if not hasattr(self, 'unit'):
            v = (ctypes.c_uint32 * 2)(); ctypes.CDLL(None).mach_timebase_info(v); self.unit = v[0] / v[1] / 1e9
        return ticks * self.unit

    @staticmethod
    def moving(was, now, took):
        """True if anything grew, False only if everything was read and nothing did, None if that is not known."""
        if not was or took < 5: return None
        grew = [None if a is None or b is None else b - a > least for a, b, least in zip(was, now, (.02 * took, .005 * took, 1 << 20))]
        return True if True in grew else None if None in grew else False


# ------------------------------------------------------------------ words of the app → words of the events
def stage(status):
    """What a worker says it does, as one of the stages of triggers.json."""
    for word, names in (('waiting', ('Waiting',)), ('loading', ('Loading', 'Starting')), ('reading', ('Reading', 'Going through', 'Searching', 'Looking at', 'Listening')), ('thinking', ('Generating', 'Thinking')),
                        ('making', ('Planning', 'Making', 'Rendering', 'Building', 'Working on', 'Editing', 'Animating', 'Writing the'))):
        if str(status).startswith(names): return word


def because(message, table, other):
    """The first word of the table whose pattern is in a sentence of the app."""
    return next((w for w, p in table if re.search(p, str(message or ''), re.I)), other)


LOST = (('space', r'free disk space|disk is almost full|no free space'), ('changed', r'no longer the ones'), ('limited', r'limiting requests'), ('checksum', r'checksum|is incomplete|not the file that'), ('connection', r'connection|could not be reached|not reach|offline|timed out|internet'),
        ('write', r'could not (?:write|save|prepare)'), ('not_allowed', r'access|token|licen[cs]e|permission'))
UNREAD = (('password', r'password'), ('damaged', r'damaged|contents do not match|has a mistake'), ('too_big', r'up to \d+ [MG]B|too many pixels|unusually large'), ('scan', r'scan|no text'), ('kind', r'cannot be (?:attached|read)|not plain text|not UTF-8'), ('missing', r'not a regular file|no longer|is empty'))
FAILED = (('memory', r'memory'), ('version', r'newer version|not support|unsupported'), ('damaged', r'damaged|checksum|corrupt'), ('answer', r'usable answer'), ('engine', r'\bengine\b|\bworker\b|\b(?:ended|exited|stopped|crashed)\b'))

PAGE = (('sign_in', r'private detail|password|Only the owner'), ('late', r'did not respond|too long'), ('offline', r'offline|no internet|connection'), ('window', r'window (?:was closed|could not)|program that works there'), ('not_allowed', r'not allowed|does not let|robots|declined'), ('gone', r'could not be loaded|not found|No page is open'))
APP = (('permission', r'macOS does not allow|macOS gives no access|Screen Recording'), ('person', r'You were using|you were working'), ('app_closed', r'Another app runs|could not be opened|No app with that name|could not be started|Choose an app'), ('changed', r'changed|another place|in front now|no control with|not certain any more'))
FILE = (('outside', r'not inside|outside this folder|belongs to DENBOX'), ('there_already', r'already (?:there|exists)|in its place'), ('full', r'disk is full|no space'), ('permission', r'read-only|passwords or keys|Trust this folder|cannot be read'), ('missing', r'no longer there|not there|not a text file|no such'), ('changed', r'changed|not found exactly|appears \d+ times'))
LINK = (('changed', r'changed since'), ('late', r'in time|too long|did not (?:answer|respond)'), ('password', r'password|sign in|40[13]|key'), ('refused', r'refused|not allowed|switched off|permission'))
BARRED = (('permission', r'not allowed in|no permission|not allowed'),)
RENDER = (('full', r'space|ENOSPC'), ('memory', r'memory'), ('too_long', r'too long|at most'), ('engine', r'engine|not installed'))


def sound(path):
    """Whether a file that was made can be opened, as far as that can be told without opening it in its program."""
    f = pathlib.Path(path)
    try:
        if f.is_symlink() or not f.is_file() or not f.stat().st_size: return False
        if f.suffix in ('.docx', '.xlsx', '.pptx'):
            with zipfile.ZipFile(f) as z: return z.testzip() is None and '[Content_Types].xml' in z.namelist()
        with f.open('rb') as r: head = r.read(16)
        return {'.pdf': head[:5] == b'%PDF-', '.png': head[:8] == b'\x89PNG\r\n\x1a\n', '.wav': head[:4] == b'RIFF', '.mp4': head[4:8] == b'ftyp'}.get(f.suffix, True)
    except (OSError, zipfile.BadZipFile, RuntimeError, ValueError, EOFError): return False


def safe(f):
    """For everything that studio.py calls: a mistake in here must never cost an answer, a message or the timer. It is counted, and the way of the app goes on as without the engine."""
    @functools.wraps(f)
    def go(self, *a, **k):
        try: return f(self, *a, **k)
        except Exception: self.desk.left['error'] += 1; traceback.print_exc()
    return go


OWNED = frozenset(('stuck', 'repeats', 'repeats_at_once', 'cut', 'nothing_came', 'no_room', 'endless_thinking', 'not_shown', 'silent_note', 'long_reading', 'stuck_away', 'cut_by_hand', 'nothing_by_hand'))   # these rules are carried out by replyhost.py, whether this engine is there or not


class Care:
    """One for the open app. Functions without a note are called on the main thread."""
    def __init__(self, g, left, path=None):
        self.g, self.left, self.here = g, left, threading.local()
        self.E, self.M = (types.SimpleNamespace(**runpy.run_path(str(HERE / n))) for n in ('events.py', 'mend.py'))
        self.turns = collections.OrderedDict()   # turn → what is known of an answer since the app was opened
        self.ended, self.lost = {}, {}           # program → how much of its text is kept, for one that a repair ended; turn → text that was streamed and is not in the saved answer
        self.tight = False; self.goes, self.failed_at = {}, {}; self.keys, self.loads, self.unread, self.speeds = {}, {}, [], {}
        self.refused, self.net = collections.deque(maxlen=20), None
        self.next, self.pulse, self.beat_, self.reloading = None, Pulse(), None, False
        self.level = self.heat = self.wanted = self.waited = self.talkroom = self.nudged = None; self.disk = self.frozen = self.times = 0; self.quietly = None; self.gone = ''; self.connected = runpy.run_path(str(HERE / 'online.py'))['connected']; self.frozeslept = self.knowstopped = self.degraded = False
        self.mind, self.began, self.notice = None, time.time(), None; care = self
        self.texts = collections.OrderedDict()   # origin → the last texts about it, for the engine; only in memory, never in an event, a record or a question to somebody outside

        class Mender(self.M.Mender):
            def work(self, job):   # the functions of the host hear whether somebody pressed a button. What is to be said now, or tried again, needs the timer
                care.here.person, care.here.small = job.person, False
                try: super().work(job)
                finally: care.here.person = care.here.small = False; g['AppHelper'].callAfter(care.arm)

        class Desk(self.E.Desk):
            def _weigh(self, r, e, now):   # what replies.py decides for every answer is not decided a second time here
                if not (g.get('lives') and r['id'] in OWNED): super()._weigh(r, e, now)

            def booked(self, rule, i, what):
                """What was done for an answer without this desk, so that its counts and “How this answer was made” know it."""
                with self.lock:
                    r, t = self.all.get(rule), care.turns.get(i)
                    if not r: return
                    c = self.counts.setdefault(rule, dict(fired=0, mended=0, failed=0, last=0)); self.dirty = True
                    if what == 'fired': c['fired'] += 1; c['last'] = int(self.clock())
                    elif what in ('mended', 'failed'): c[what] += 1; self._put(r, dict(origin='turn:%d' % i, room=t.room if t else None, turn=i, seen={}), what, '')

            def _put(self, r, e, state, text, offer=(), more='', by=''):   # for “How this answer was made”
                super()._put(r, e, state, text, offer, more, by); t = care.turns.get(e['turn']); care.questions += bool(offer)
                if t: t.did.append(dict(text=r['title'] + WENT[state], by='person' if getattr(care.here, 'person', False) else 'small' if getattr(care.here, 'small', False) else 'code', state='done' if state == 'mended' else 'unknown' if state == 'unknown' else 'failed', at=time.time()))

            def _adds(self, job):   # what could still help stands there as a button, without a word of the engine
                offer, say = super()._adds(job); return offer or getattr(job, 'left', ()), say

            def _over(self, job, outcome, by):   # a repair that somebody pressed and that was seen to work is offered at once the next time (enginelearn.py)
                if outcome not in ('mended', 'stopped', 'not_needed') and job.rule['wants_model'] and not job.person and threading.current_thread() is not threading.main_thread():
                    with contextlib.suppress(Exception): job.left = care.choices(job.rule, job.event)   # before the lock is taken: a look at the page waits for the main thread, which may wait for the lock
                got = super()._over(job, outcome, by)
                if got and job.person and job.names and care.mind: care.mind.pressed(job.rule, job.names[0], outcome)
                return got
        self.mender = Mender(self)
        self.questions = 0; self.desk = Desk('.', time.time, self.mender.act, self.told, path); self.before = self.sums()

    # ------------------------------------------------------------ the timer and what goes in
    def onmain(self, f): return f() if threading.current_thread() is threading.main_thread() else self.g['onmain'](f)

    def say(self, kind, origin, **k):
        """From any thread."""
        i = self.desk.say(kind, origin, **k); self.g['AppHelper'].callAfter(self.arm); return i

    def about(self, kind, i, **k):
        """Something about an answer."""
        t = self.turns.get(i); return self.say(kind, 'turn:%d' % i, revision=t.rev if t else 0, room=t.room if t else None, turn=i, **k)

    def acted(self, i):
        """dict(acted=…): whether a task of this message has begun steps. {} if that cannot be read; a rule for which it matters does nothing then."""
        g, run = self.g, self.g['agent'].run
        if run and run.get('turn') == i and run.get('steps'): return dict(acted=True)
        try:
            with contextlib.closing(sqlite3.connect('file:history.db?mode=ro', uri=True, timeout=1)) as db:   # a reader of its own: the watchdog asks from another thread, also while the main thread is stuck
                row = db.execute("select stats from turns where id=? and kind='agent'", (i,)).fetchone(); n = json.loads(row[0] or '{}').get('run') if row else None
                steps = db.execute('select steps from agent_runs where id=?', (n,)).fetchone() if type(n) is int else None
            if steps and json.loads(steps[0] or '[]') or type(n) is int and g['agent'].journal and g['agent'].journal.steps(n): return dict(acted=True)
        except (sqlite3.Error, TypeError, ValueError, AttributeError): return {}
        return dict(acted=False)

    def speaks(self, rule): d = self.desk; return rule in d.all and rule not in d.paused and rule not in d.removed   # then the app leaves out its own sentence about the same thing

    def arm(self):
        wait = self.desk.pending()
        if self.mind and self.mind.job: wait = min(5 if wait is None else wait, 2 if self.mind.one.locked() else 5)   # only while the engine is loaded
        if wait is None or self.g['quitting'].is_set(): return
        now = time.monotonic(); at = now + max(1, min(wait, 60))
        if self.next and self.next <= at + .05: return
        self.next = at; self.g['AppHelper'].callLater(at - now, self.beat, at)

    def beat(self, at):
        if self.next != at or self.g['quitting'].is_set(): return   # an earlier one has taken its place
        self.next = None; self.tidy(); self.desk.tick(bool(self.g['job'])); self.mind and self.mind.tick(); self.arm()

    # ------------------------------------------------------------ an answer, from the question to the page
    @safe
    def asked(self, i):
        """An answer begins; its program starts in the same moment."""
        if self.mind: self.mind.busy(True)   # before the model of the person is loaded: the engine makes room
        r = self.g['db'].execute('select r.id,r.project,r.local,r.temp,t.question,t.slot,t.attached from turns t join rooms r on r.id=t.room where t.id=?', (i,)).fetchone()
        if not r: return
        parent = getattr(self.here, 'parent', None)
        if not parent:   # the person goes on: what was still to be done for earlier messages of this chat is over
            for n, t in self.turns.items():
                if t.room == r[0]: self.desk.close('turn:%d' % n)
            for a in self.left['answers']:   # also what the last session left open there
                if a['room'] == r[0] and a['turn'] != i: self.desk.close('turn:%d' % a['turn'])
        self.turns[i] = types.SimpleNamespace(p=None, room=r[0], case=(r[1] or '').startswith('Case: ') or 'case' in (r[2] or ''), temp=bool(r[3]), q=r[4] or '', slot=r[5], parent=parent, rev=0, text='', stage='', how='', keep=None,
                                              looped=False, looked=0, same=0, away=False, spoken=False, pulse=None, slept=False, down=False, did=[])
        while len(self.turns) > 200: self.turns.popitem(last=False)
        gone = sum(not (pathlib.Path('artifacts') / pathlib.Path(str(c.get('file'))).name).is_file() for c in self.g['store'].records(r[6]) if isinstance(c, dict)) if r[6] not in (None, '', '[]') else 0
        self.g['AppHelper'].callAfter(self.begun, i, gone)

    @safe
    def begun(self, i, gone=0):
        g, t = self.g, self.turns.get(i)
        if g['job'] and self.mind: self.mind.begins = 0   # its program runs: from now on that counts
        if not t: return
        if g['job'] and not any(o.p is g['job'] for o in self.turns.values() if not o.how) and not t.how: t.p = g['job']
        t.away, t.spoken = i in g['stayed'], bool(g['talk'])
        self.about('answer.asked', i, parent=t.parent, away=t.away, temp=t.temp, waits=False)
        plain = lambda s: ' '.join(s.split()).casefold(); t.same = 0 if t.parent else sum(o.room == t.room and not o.parent and plain(o.q) == plain(t.q) for o in self.turns.values())   # said when the answer is there: the engine works only then
        if gone: self.about('message.no_files', i, missing=gone, sent=True)

    def whose(self, turn):
        """For an answer that DENBOX does not compute itself: 'near' if its program surely runs on this Mac, otherwise 'far'."""
        by = self.g['answered_by'].get(turn); e = self.g['hub'].installed().get(by[1]) if isinstance(by, tuple) else None; return 'far' if not e or self.g['outgoing'].asks(e) else 'near'

    @safe
    def anew(self, i, p):
        """The same answer goes on in another program (replyhost.py)."""
        t = self.turns.get(i)
        if t: t.p, t.how, t.text, t.stage, t.keep, t.looped, t.looked, t.pulse = p, '', '', '', None, False, 0, None

    @safe
    def booked(self, rule, i, what): self.desk.booked(rule, i, what); self.arm()

    @safe
    def step(self, v, p, i):
        """A line of the worker."""
        t = self.turns.get(i)
        if not t or t.p is not p: return
        t.slept = False; at = 'writing' if v.get('stream') else stage(v['status']) if v.get('status') else None
        if at == 'thinking' and t.text: at = 'writing'
        if v.get('stream'):
            t.text, now = v['stream'], time.monotonic()
            if not t.looped and not t.spoken and len(t.text) >= 240 and now - t.looked >= 1:
                t.looked = now; keep = self.E.loops(t.text)
                if keep is not None: t.looped, t.keep = True, keep; self.about('answer.repeats', i, chars=keep, wanted=self.E.wants_repeats(t.q), away=t.away, case=t.case, **self.acted(i))
        if at and at != t.stage: t.stage = at; self.about('answer.step', i, stage=at)

    @safe
    def quiet(self, job, silent, gap):
        """From the watchdog, every two seconds. True if the engine looks after this silence, so that the app need not speak of it."""
        apart = time.time() - time.monotonic(); slept = self.beat_ is not None and apart - self.beat_ > 5; self.beat_ = apart
        if slept:
            for t in list(self.turns.values()): t.slept = True
        if gap > 6: self.frozen = max(gap, self.frozen); self.frozeslept = slept or self.frozeslept
        elif gap < 2 and self.frozen: self.say('app.froze', 'app', seconds=self.frozen, slept=self.frozeslept); self.frozen, self.frozeslept = 0, False
        i, t = next(((i, t) for i, t in list(self.turns.items()) if t.p is job and not t.how), (None, None))
        if not job or not t or t.spoken or job.poll() is not None: return False
        now = time.monotonic()
        if silent < 30: t.pulse = None; return False
        if t.pulse and now - t.pulse[0] < 28: return t.pulse[2]
        got = self.pulse.read(job.pid) if not t.away else None
        moving = Pulse.moving(t.pulse and t.pulse[1], got, now - t.pulse[0]) if t.pulse and got else None
        mine = moving is False or t.away or moving is True and t.stage == 'reading'; t.pulse = (now, got, mine)
        if silent >= 60: self.about('answer.silent', i, silent_s=silent, alive=True, asks=False, slept=t.slept, away=t.away, **(dict(whose=self.whose(i)) if t.away else {}), chars=len(t.text), **self.acted(i), **(dict(stage=t.stage) if t.stage else {}), **({} if moving is None else dict(moving=moving)))
        return mine

    @safe
    def over(self, p, i, result):
        """The program of an answer has ended, and finish() has not saved it yet. Says how it ended; for one that a repair ended it also puts the text there that is worth keeping."""
        g, t = self.g, self.turns.get(i)
        if self.mind: self.mind.begins = 0   # also for one that was over before anybody looked
        if not t or t.p is not p: self.ended.pop(p, None); return ''
        unfit = result.pop('unfit', None); rc, broke, late, stats = result.get('_rc') or 0, result.get('broke'), result.pop('late', 0), result.get('stats') if isinstance(result.get('stats'), dict) else {}
        text, answer, bare, render = t.text.strip(), str(result.get('answer') or ''), False, False; ours = self.ended.pop(p, False)
        if p in g['stopped']: how = 'stopped'
        elif result.get('handoff'): how = 'handed'
        elif ours is not False:
            how = 'ours'; text = (t.text if ours is None else t.text[:ours]).strip(); keep = {k: v for k, v in result.items() if k == 'files'}; result.clear(); result.update(keep, answer=text or ENDED, _rc=0)
        elif unfit: how = 'refused'; self.unfit(*unfit)   # a second try would end in the same way
        elif late: how = 'late'
        elif rc < 0: how = 'signal'
        elif answer.startswith('Render failed'): how, render = 'whole', True   # the words were there; the file is a matter of its own
        elif answer.startswith('Could not finish') and not (broke or rc or text or re.search(r'\bmemory\b', answer, re.I)): how = 'refused'   # it said why before it began, for example that the message is too long: a second try would end in the same way
        elif broke or rc or answer.startswith(('Worker failed', 'Could not finish')): how = 'broke'
        elif answer.startswith('The reasoning budget was reached'): how, bare = 'whole', True
        elif not answer.strip() and not result.get('files'): how = 'empty'
        else: how = 'limit' if stats.get('cut') else 'whole'
        t.how = 'empty' if bare else 'failed' if render or how == 'refused' else how; t.stage = ''
        if t.looped and how != 'ours': t.rev += 1   # the worker was first: what waited for this message is over
        short = how == 'signal' and rc == -9 and (self.level or 1) >= 2 or how == 'broke' and bool(re.search(r'\bmemory\b', answer, re.I))   # macOS ends a program by force when memory runs out, but others do that too: only when it had been short
        self.about('answer.ended', i, how=how, chars=len(text), away=t.away, case=t.case, spoken=t.spoken, short_memory=short, **self.acted(i))
        if bare: self.about('answer.thinking', i, share=1.0, deep=g['store'].prefs.get('depth') == 'Deep', away=t.away, **self.acted(i))
        if render: self.note('turn:%d' % i, 'the program that makes the file', answer); self.about('file.failed', i, why=because(answer, RENDER, 'other'), away=t.away, stopped=False, **self.acted(i))
        if text and not stats and how in ('whole', 'broke', 'signal', 'late', 'empty') and not render and ' '.join(text.split())[:-12] not in ' '.join(answer.split()): self.lost[i] = t.text
        return how

    def fell(self, i, t):
        """The breaker of health.py had enough: from here on nothing is asked again by itself."""
        g = self.g
        if t.down or t.how not in ('broke', 'signal', 'late', 'failed', 'empty') or g['breaker'].state != 'DEGRADED': return
        t.down = True; self.desk.close('turn:%d' % i); t.rev += 1; self.say('engine.degraded', 'engine', revision=self.boxed(), fails=g['breaker'].limit, answering=bool(g['job']))

    @safe
    def saved(self, i, row):
        """putanswer() has written this answer, also one that waited for it or that the app wrote itself. Whether it is shown again is decided by a rule and nowhere else."""
        g, t = self.g, self.turns.get(i)
        if t and t.how == 'handed': return
        if t: self.fell(i, t)
        r = g['db'].execute('select room,slot,question from turns where id=?', (i,)).fetchone(); plain = lambda s: ' '.join(str(s or '').split()).casefold(); answer = str(row[0] or '')
        if not r: return
        before = g['db'].execute('select question,response from turns where room=? and active=1 and slot<? and response is not null order by slot desc limit 1', (r[0], r[1] if r[1] is not None else i)).fetchone() or ('', '')
        self.say('answer.saved', 'turn:%d' % i, revision=t.rev if t else 0, room=r[0], turn=i, open=r[0] == g['store'].current, chars=len(answer), shorter=i in self.lost and plain(self.lost[i]) not in plain(answer),
                 same=bool(t) and t.how in ('whole', 'limit') and plain(answer) == plain(before[1]), same_question=plain(r[2]) == plain(before[0]))
        if t and t.same > 1 and t.how in ('whole', 'limit'): self.say('request.again', 'room:%d' % r[0], room=r[0], times=t.same, wanted=self.E.wants_repeats(t.q)); t.same = 0
        g['AppHelper'].callAfter(self.peek, i)

    @safe
    def late(self, i, chars):
        """The page has not confirmed a saved answer although its chat is open in a window that can be seen, for example in a chat that was opened only now."""
        t = self.turns.get(i); self.say('answer.saved', 'turn:%d' % i, revision=t.rev if t else 0, room=self.g['store'].current, turn=i, open=True, chars=chars, shorter=False, same=False, same_question=False)

    @safe
    def stood(self, i, chars):
        """The page says that it has drawn this answer (enginepage.py)."""
        t = self.turns.get(i); self.say('answer.shown', 'turn:%d' % i, revision=t.rev if t else 0, room=self.g['store'].current, turn=i, chars=chars)

    @safe
    def kept(self, i, result):
        """The answer is saved, or it waits to be saved, and the page was told."""
        g, t = self.g, self.turns.get(i)
        if not t or t.how == 'handed': return
        answer, stats = str(result.get('answer') or ''), result.get('stats') if isinstance(result.get('stats'), dict) else {}
        self.fell(i, t)
        if i in g['unsaved']: return
        if t.how in ('whole', 'limit') and (why := self.E.oddity(answer)): self.about('answer.odd', i, why=why, chars=len(answer), away=t.away, case=t.case, **self.acted(i))
        if t.how == 'whole' and stats.get('speed') and not t.away:
            mine = self.speeds.setdefault(str(stats.get('key')), collections.deque(maxlen=20))
            if len(mine) >= 5: self.about('answer.slow', i, share=stats['speed'] / statistics.median(mine), saver=g['powermode']()[0] == 'Battery saver', long=(stats.get('read') or 0) > 6000)
            mine.append(stats['speed'])
        if made := [f for f in result.get('files') or [] if isinstance(f, str) and f.startswith('Harbor-%d.' % i)]: self.about('file.made', i, whole=all(sound(pathlib.Path('artifacts') / f) for f in made), away=t.away, **self.acted(i))

    def boxed(self):
        """Each time the breaker opens is a case of its own, so the question comes again."""
        if not self.degraded: self.times = self.fresh('engine')
        self.degraded = True; return self.times

    def peek(self, i):
        """Asks the page whether the answer stands there, or in another chat. The page draws in the same moment in which it is told, and what is asked after that is answered after that. In a window that can be seen it
        says by itself what it has painted (stood); one that is hidden paints nothing, and then this look counts."""
        t = self.turns.get(i); r = self.g['db'].execute('select room from turns where id=?', (i,)).fetchone(); seen = self.g['inview']([i])[i] == 'here'
        if not r: return
        def back(v, error):
            with contextlib.suppress(TypeError, ValueError):
                v = json.loads(v)
                if v['there'] and v['room'] is not None and v['room'] != r[0]: self.say('answer.misplaced', 'turn:%d' % i, revision=t.rev if t else 0, room=r[0], turn=i, saved=True)
                elif not seen and v['done'] and v['chars'] and v['room'] == r[0]: self.stood(i, v['chars'])
        self.g['view'].evaluateJavaScript_completionHandler_(LOOK % i, back)

    @safe
    def cannot(self, i, e):
        """An answer could not be written."""
        s = self.g['store']; self.about('answer.unsaved', i, why='full' if s.diskfull(e) else 'damaged' if s.damaged(e) else 'locked' if 'locked' in str(e) else 'other')

    @safe
    def halt(self):
        """The person pressed Stop. Called before anything is ended, so that no repair begins any more."""
        if self.mind: self.mind.stop()
        g = self.g; now = [i for i, t in self.turns.items() if t.p is g['job'] and g['job'] and not t.how]
        with self.desk.lock: now += [j.event['turn'] for j in self.desk.running.values() if j.event['turn'] is not None and j.event['kind'].startswith(('answer.', 'file.'))]   # also what a repair is just about to begin
        for i in now: self.desk.close('turn:%d' % i)
        if g['agent'].run: self.desk.close('task:%d' % g['agent'].run['id'])

    # ------------------------------------------------------------ the page
    def sent(self, data):
        """Everything that goes to the page comes by here, on its way: the progress of downloads and tests, the end of voice chat. Gives the function that hears whether the page could take a chat."""
        try: self.noticed(data)
        except Exception: self.desk.left['error'] += 1   # bookkeeping must never cost a message to the page
        if 'rows' not in data or 'current' not in data: return None
        i, room = next((r[0] for r in reversed(data['rows']) if r[1] is not None), None) if data['rows'] else None, data['current']
        def back(v, error):
            if error is None or error.code() != 4 or i is None: return   # 4: the page threw an error. An answer that is no text gives another number, and is none
            now = time.monotonic(); self.refused.append(now); times = sum(now - x < 60 for x in self.refused); t = self.turns.get(i)
            self.say('page.refused', 'turn:%d' % i, revision=t.rev if t else 0, room=room, turn=i, times=times)
        return back

    def noticed(self, data):
        if v := data.get('modelProgress'): self.model(v)
        if v := data.get('talk'):
            if self.g['talk']: self.talkroom = self.g['talk']['room']; self.mind and self.mind.busy()
            if v.get('to') != 'comp' and 'ended' in v: self.say('voice.ended', 'voice', why=v['ended'], by_person=v['ended'] in ('ended', 'moved', 'task'))
        if (v := data.get('knowledge')) and 'failed' in v:
            why = ['stopped'] if v.get('stopped') else [because(w, UNREAD, 'engine') for w in v['failed']]
            for w in dict.fromkeys(why): self.say('document.unread', 'knowledge', why=w, by_person=self.knowstopped)
            self.knowstopped = False

    @safe
    def pagegone(self, ends):
        """The process that draws the page has ended; the app loads the page anew by itself. Called before what is unsaved in it is forgotten."""
        d = self.g['dev']; self.say('page.ended', 'app', times=ends + 1, unsaved_files=bool(d.unsaved or getattr(d, 'edited', 0)))

    @safe
    def pageready(self): self.say('page.ready', 'app')

    @safe
    def told(self, v):
        """A sentence for the person, with buttons if it is a question. The app has said some of them already."""
        if v['state'] in SAID.get(v['rule'], ()): return
        g, text = self.g, v['say'] + (' (%d more like this)' % v['more'] if v['more'] else ''); room = v['room']
        if room is not None and room != g['store'].current and (title := g['db'].execute('select title from rooms where id=? and trashed=0', (room,)).fetchone()): text = '“%s”: %s' % (title[0], text)
        q = self.desk.questions.get(v['ask']) if v['ask'] else None; does = [(n, o) for n, o in enumerate(v['options']) if q and q[2][n]]
        press = lambda n: "()=>post('chosen',{ask:%d,n:%d})" % (v['ask'], n); say = json.dumps(text)
        if does: self.notice = v['ask']   # one question at a time, and it stays until it is answered or over
        if v['rule'] == 'disk_full': self.tight = True; js = "noticeKeep('disk',%s)" % ','.join((say, *self.way(v)))   # it stays until there is room (look)
        elif not does: key = "noticeKeep('model'," if v['rule'] in ('model_gone', 'model_record') else 'message('; js = key + ','.join((say, *self.way(v))) + ')'   # the first stays until the model is there (look)
        elif len(does) == 1: js = "noticeKeep('repair',%s,%s,%s)" % (say, json.dumps(does[0][1]), press(does[0][0]))
        else: js = "noticeKeep('repair',%s,%s,()=>{modalStart(%s);el(modal,'p',%s,'muted');%s;command('x',%s,()=>{});icons()})" % (say, *map(json.dumps, ('Answer', 'What happened?') if 'settled' in q[2] else ('Choose', 'What shall DENBOX do?')), say, ';'.join("command('check',%s,%s)" % (json.dumps(o), press(n)) for n, o in does), json.dumps('I do not know' if 'settled' in q[2] else 'Leave it as it is'))
        g['view'].evaluateJavaScript_completionHandler_(js + ';0', None)

    def way(self, v):
        """The button of a sentence that offers no repair: the article for the cause that the program wrote, else the page of Preferences that the sentence names, else the article of the rule. As the last arguments of message()."""
        rows, cause = self.texts.get(v['origin']) or (), None
        if rows and self.mind and v['state'] != 'mended': cause = self.mind.X.article(rows[-1]['text']); cause = 'download-stopped' if cause == 'offline' and v['rule'].startswith('download') else cause
        page = re.search(r'Preferences, (%s)\b' % '|'.join(PAGES), v['say']); text = cause or not page and v['state'] != 'mended' and ARTICLES.get(v['rule'])
        if text: return json.dumps('What to do'), "()=>helpOpen(%s)" % json.dumps(text)
        return (json.dumps('Open Preferences'), "()=>settings(%s)" % json.dumps(PAGES[page[1]])) if page else ()

    def useful(self, name, event):
        """Whether this repair can be done now and has something to do. Plain looks."""
        to = str(event.get('origin')).partition(':')[0]
        idle = dict(reload_page=lambda: self.page_answers(), clear_leftovers=lambda: not self.leftovers(), free_engine=lambda: not self.engine_idle(), look_again=lambda: to not in ('step', 'task'), wait_and_resume=lambda: to not in ('room', 'task'))
        r = self.mender.all.get(name); return bool(r) and not r.outside and not idle.get(name, lambda: False)() and bool(r.can(event))

    def choices(self, rule, event):
        """The repairs of a rule as buttons."""
        names = [n for n in rule['may'] if n not in ('tell', 'ask') and self.useful(n, event)][:3]
        return [(self.M.LABELS.get(n, n.replace('_', ' ').capitalize()), n) for n in names] + [('Leave it as it is', '')] if names else ()

    def tidy(self):
        """Takes a question away that is over, for example because the message was asked again."""
        if self.notice is not None and self.notice not in self.desk.questions: self.notice = None; self.g['view'].evaluateJavaScript_completionHandler_("noticeKept.delete('repair')&&noticeRest();0", None)

    @safe
    def chosen(self, ask, n):
        """The person pressed a button of a question."""
        if type(ask) is not int or type(n) is not int: return
        q = self.desk.questions.get(ask); turn = q and q[0]['turn']; name = q[2][n] if q and 0 <= n < len(q[2]) else ''
        if name in ('ask_again', 'continue_once') and turn is not None and not self.own(turn):   # a model outside this Mac: the way of the page, with its question about what is sent
            row = self.newest(turn); g, t = self.g, self.turns.get(turn)
            if not row or row[1] != g['store'].current: return g['send']({'notice': 'Open the chat of that message first, then press the button below it.'})
            self.desk.close(q[0]['origin']); go = lambda: g['delegate'].act(dict(action='ask', q=CONTINUE, made=1) if name == 'continue_once' else dict(action='ask', q=row[2], replace=turn))
            if not (t and t.p and t.p is g['job'] and not t.how): return go()
            threading.Thread(target=lambda: self.end_worker(turn, lambda: True) and g['AppHelper'].callAfter(go), daemon=True).start(); return   # the old request still waits for its answer: the press ends it first
        if not self.desk.chosen(ask, n): self.g['send']({'notice': 'That question is no longer open.'})
        self.arm()

    # ------------------------------------------------------------ models, tasks, voice and the Mac
    @safe
    def model(self, v):
        key, state = str(v.get('key')), v.get('state'); origin = 'model:' + self.E.mark(key); self.keys[origin] = key; now = time.monotonic(); was = self.loads.get(key) or {}
        self.loads[key] = dict(at=was.get('at', 0))
        if state in ('DOWNLOADING', 'VERIFYING'):
            if now - was.get('at', 0) >= 5 and not v.get('lost') and not v.get('dear'): self.loads[key]['at'] = now; self.say('download.step', origin, checking=state == 'VERIFYING')
        elif state in ('PAUSED', 'CANCELED'):
            if key != self.nudged: self.desk.close(origin)
        elif v.get('tight'): self.say('model.failed', origin, revision=self.again(origin), why='memory', answering=bool(self.g['job']))
        elif state == 'FAILED' and 'check' in v: self.note(origin, 'the test of the model', v.get('message')); threading.Thread(target=self.tested, args=(origin, key, because(v.get('message'), FAILED, 'other')), daemon=True).start()
        elif state == 'FAILED': self.failed_at[key] = now; self.failed(origin, key, v.get('message'))
        elif state == 'INSTALLED': self.say('download.ended', origin, revision=self.again(origin), how='whole')
        elif state == 'READY' and not v.get('testing'): self.say('model.ready', origin, revision=self.again(origin))

    def tested(self, origin, key, why):
        """In a thread: a model did not pass its test. If one of its files is damaged, that is the reason, and no second test helps."""
        try: kind = '' if why == 'version' else self.g['health'].unusable(self.g['hub'].installed().get(key))[0]
        except Exception: kind = ''   # what cannot be looked at is not called damaged
        def say(): self.unfit(kind, key) if kind in ('damaged', 'wrong') else self.say('model.failed', origin, revision=self.again(origin), why=why, answering=bool(self.g['job']))
        self.g['AppHelper'].callAfter(say)

    def again(self, origin):
        """An origin that was closed (Pause, Cancel) counts anew when it goes on."""
        r = self.desk.revs.get(origin); return (r[0] + 1 if r[1] else r[0]) if r else 0

    def failed(self, origin, key, message):
        """What a failed download needs to know about the connection takes a moment, so it is asked beside the window."""
        self.note(origin, 'the program that loads the model', message); g = self.g; e = g['hub'].registry().get(key); held = bool(isinstance(e, dict) and e.get('held')); why = because(message, LOST, 'other'); flight = bool(g['flights'].refused('D3')); rev = self.again(origin)
        def look():
            costly = None
            with contextlib.suppress(Exception): costly = bool(g['costly']())
            self.say('download.ended', origin, revision=rev, how='failed', why=why, held=held, flight=flight, **({} if costly is None else dict(costly=costly)))
        threading.Thread(target=look, daemon=True).start()

    def unfit(self, kind, key):
        """The files of the model are the reason that no answer came (health.unusable). One that is gone is said beside the message only: nothing here can bring it back."""
        e = self.g['hub'].registry().get(key); origin = 'model:' + self.E.mark(key); self.keys[origin] = key
        if kind != 'gone': self.say('model.damaged', origin, revision=self.again(origin), ours=bool(isinstance(e, dict) and e.get('commit') and e.get('files')), inner=False, whole=False)

    @safe
    def spoke(self, code):
        """From any thread. Reading aloud has ended; a negative number is a signal, and those come from DENBOX or the person."""
        if code: self.g['AppHelper'].callAfter(self.say, 'speech.failed', 'voice', by_person=code < 0) if code > 0 else None

    @safe
    def knowstop(self): self.knowstopped = True   # Stop for the reading of documents

    @safe
    def typed(self, e):
        s = self.g['store']; self.say('typed.unsaved', 'app', why='full' if s.diskfull(e) else 'damaged' if s.damaged(e) else 'locked' if 'locked' in str(e) else 'other')

    def note(self, origin, whose, text):
        """What a program wrote about a failure, for the engine to read. The last five that differ."""
        text = str(text or '').replace(str(pathlib.Path.home()), '~').strip()[:600]; rows = self.texts.setdefault(origin, []); self.texts.move_to_end(origin)
        if text: rows[:] = [r for r in rows if r['text'] != text][-4:] + [{'from': whose, 'text': text, 'private': True}]
        while len(self.texts) > 50: self.texts.popitem(last=False)

    @safe
    def fault(self, e, x):
        """An action of the page ended with an error."""
        s = self.g['store']
        if s.damaged(e): return   # the page says it, with what to do
        if isinstance(e, sqlite3.OperationalError) and 'locked' in str(e): return self.say('database.trouble', 'app', why='locked')
        self.note('app', 'the message of the error', '%s: %s' % (type(e).__name__, e)); self.say('app.error', 'app', place=PLACES.get(x.get('action') if isinstance(x, dict) else '', 'other'))

    @safe
    def task(self, run, state='done', answer=''):
        """A task of the agent has ended. A step that was sent and whose end nobody saw stays open until somebody has looked. If it ended at a step that did not work, the reason is said once."""
        steps = run.get('steps') or (); o = 'task:%d' % run['id']; self.desk.close(o); me = dict(revision=self.again(o), turn=run.get('turn')); self.quietly = None; open_ = False   # what was asked while it ran is over
        for s in steps:
            r = s.get('receipt') or {}
            if r.get('state') == 'unknown': open_ = True; k = 'step:' + r['key'] if re.fullmatch(r'\d+-\d+', str(r.get('key'))) else 'call:%d-%d' % (run['id'], s['n']); self.note(k, 'the record of the step', '%s. %s %s' % (s.get('title') or s.get('name'), r.get('evidence') or '', s.get('detail') or '')); self.say('action.unknown', k, turn=run.get('turn'))
        if steps and self.E.oddity(str(answer or '')) == 'letters': self.say('answer.odd', o, why='letters', chars=len(answer), away=False, case=False, acted=True, **me)
        if state == 'failed': return self.say('task.left', o, steps=len(steps), unknown_step=open_, given_up=False, **me)   # its program ended
        s = steps[-1] if steps else {}
        if state == 'stopped' or s.get('state') != 'failed' or (s.get('receipt') or {}).get('state') in ('unknown', 'verified'): return
        says = s.get('detail'); find = lambda table: because(says, table, None)
        if s.get('outside'): kind, why = 'link.failed', find(LINK) or 'ended'
        elif s['name'] == 'run_command' and s.get('ran') and str(says).startswith('Did not finish'): kind, why = 'tool.ended', 'late'
        elif run['mode'] == 'Browse': kind, why = 'browser.failed', find(PAGE)
        elif run['mode'] == 'Computer': kind, why = 'control.lost', find(APP)
        else: kind, why = 'files.refused', find(FILE) if s['name'] in ('edit_file', 'create_file') else None
        if why is None and find(BARRED): kind, why = 'tool.ended', 'permission'
        if why: self.note(o, 'the record of the step', '%s. %s' % (s.get('title') or s.get('name'), says)); self.say(kind, o, why=why, **me)

    def tasks(self, now):
        """Every twenty seconds while a task runs: does it get on, or does it do the same step again and again?"""
        run = self.g['agent'].run
        if not run: self.quietly = None; return
        o = 'task:%d' % run['id']; steps = run.get('steps') or []; last = steps[-1] if steps else {}
        alike = [(s['name'], s['target'], s['state'], s['detail']) for s in steps if s['state'] != 'working']; n = next((k for k, x in enumerate(reversed(alike)) if x != alike[-1]), len(alike))
        if n >= 3: self.say('tool.again', o, revision=self.again(o), times=n, turn=run.get('turn'))
        if steps and run.get('stream') and self.E.loops(run['stream']) is not None: self.say('answer.repeats', o, revision=self.again(o), chars=len(run['stream']), wanted=self.E.wants_repeats(run['task']), away=False, case=False, acted=True, turn=run.get('turn'))
        mark = run['id'], len(steps), last.get('state'), run.get('status'), len(run.get('stream') or '')
        if not self.quietly or self.quietly[0] != mark:
            if self.quietly and self.quietly[4]: self.desk.close(o)   # it gets on again, so the question is over
            self.quietly = [mark, now, None, now, False]; return
        silent = now - self.quietly[1]
        if silent < 120 or run.get('waiting') or self.g['agent'].proc is None: return
        def look():   # the clocks of its program: ioreg takes a moment
            got = self.pulse.read(self.g['agent'].proc.pid); was = self.quietly and self.quietly[0] == mark and self.quietly[2]; at = time.monotonic(); moving = True if last.get('name') == 'run_command' and last.get('state') == 'working' else Pulse.moving(was, got, at - self.quietly[3]) if was else None
            if self.quietly and self.quietly[0] == mark: self.quietly[2:] = [got, at, moving is False]
            if moving is not None: self.g['AppHelper'].callAfter(self.say, 'task.silent', o, revision=self.again(o), silent_s=silent, asks=bool(run.get('waiting')), paused=self.g['agent'].holding.is_set(), slept=False, moving=moving, turn=run.get('turn'))
        threading.Thread(target=look, daemon=True).start()

    @safe
    def missed(self, n, room):
        """A planned task was not done, because its model cannot answer. True if the rule says so and asks, so that the app need not."""
        o = 'schedule:%d' % n; self.say('schedule.missed', o, revision=self.fresh(o), room=room); return self.speaks('schedule_missed')

    def fresh(self, origin):
        """The same thing has happened anew: a revision that is higher than every one before, also after a new start. What was tried is kept over it, the revisions are not."""
        r = self.desk.revs.get(origin); return max(r[0] + 1 if r else 0, int(time.time()))

    @safe
    def service(self, do):
        """The local API was started or stopped in Preferences."""
        if do == 'stop': self.wanted = None

    @safe
    def look(self):
        """Every twenty seconds, from the timer that the app has anyway. Only quick looks; the memory only while a model is loaded."""
        g, now = self.g, time.monotonic()
        if g['quitting'].is_set(): return
        if g['breaker'].state != 'DEGRADED': self.degraded = False
        if not self.disk or now - self.disk > (20 if self.tight else 600):
            self.disk = now; free = shutil.disk_usage('.').free / 1e9; self.say('mac.disk', 'app', free_gb=free, leftovers=not g['job'] and self.leftovers() > 0, making=bool(g['job']))
            if self.tight and free >= 5: self.tight = False; g['view'].evaluateJavaScript_completionHandler_("noticeKept.delete('disk')&&noticeRest();0", None)   # it is not true any more
        if g['job'] or self.engine_idle(): threading.Thread(target=self.memory, args=(bool(g['job']),), daemon=True).start()
        if self.mind and self.mind.due(time.time()): threading.Thread(target=self.mind.review, args=(time.time(),), daemon=True).start()
        if not g['job'] and (g['hub'].active() or {}):
            for room, _ in g['store'].waiting():
                if not (g['store'].waits(room) or {}).get('why'): self.say('question.waits', 'room:%d' % room, room=room, why='model', can=True)
        self.tasks(now); there = self.connected()
        if there and self.net is False: self.say('net.back', 'net', revision=self.fresh('net'))
        self.net = self.net if there is None else there; why = g['hub'].trouble()
        if why and why != self.gone: self.say('model.gone', 'chosen', revision=self.fresh('chosen'), why='record' if 'record of the chosen model' in why else 'program' if re.search(r'oMLX|connected to|address', why) else 'disk')
        if self.gone and not why: g['view'].evaluateJavaScript_completionHandler_("noticeKept.delete('model')&&noticeRest();0", None)   # it is not true any more
        self.gone = why
        run = g['agent'].run; ask = run and run.get('waiting')
        if ask:
            if not self.waited or self.waited[0] != (run['id'], ask['ask']): self.waited = (run['id'], ask['ask']), now
            self.say('approval.waits', 'task:%d' % run['id'], revision=self.again('task:%d' % run['id']), turn=run.get('turn'), seconds=now - self.waited[1], here=bool(g['app'].isActive()))
        else: self.waited = None
        try:
            v = g['serving']['running'](); state = g['serving'].get('STATE')
            if v and v.get('port'): self.wanted = dict(port=v['port'], context=v.get('context'), keep=v.get('keep'))
            elif v is None and self.wanted and state is not None:
                if state.exists(): self.say('service.ended', 'service:1', revision=self.again('service:1'), which='api', wanted=True, by_person=False)   # its file is there and nobody holds it: it did not end in the usual way
                else: self.wanted = None                                                                                                       # ended by somebody, here or in the terminal
        except (OSError, ValueError): pass

    def memory(self, answering):
        """In a thread: two small programs of macOS are asked."""
        r = self.g['perf'].sense(); level, heat = r.get('pressure'), {0: 'usual', 1: 'warm', 2: 'hot', 3: 'hot'}.get(r.get('heat'))
        if level and level != self.level: self.level = level; self.say('mac.memory', 'app', level=level, answering=answering, idle_engine=self.engine_idle())
        if heat and heat != self.heat: self.heat = heat; self.say('mac.processor', 'app', heat=heat, answering=answering)

    @safe
    def opened(self):
        """The page is there for the first time: what the last time left open."""
        g = self.g; g['AppHelper'].callLater(4, lambda: threading.Thread(target=self.wake, daemon=True).start())
        if g['boot']['abnormal'] and not g['boot']['loop']: self.say('app.ended_badly', 'start', revision=self.fresh('start'))   # for a loop the page has a question of its own
        for a in self.left['answers']: self.say('answer.left', 'turn:%d' % a['turn'], room=a['room'], turn=a['turn'], chars=a['chars'], away=not self.own(a['turn']), case=a['case'], **self.acted(a['turn']))
        for n in self.left['tasks']:
            steps = g['agent'].journal.steps(n) if g['agent'].journal else []; row = g['db'].execute('select steps from agent_runs where id=?', (n,)).fetchone()
            with contextlib.suppress(TypeError, ValueError): steps = steps or json.loads(row[0])
            turn = g['store'].runs().get(n); room = turn and (g['db'].execute('select room from turns where id=?', (turn,)).fetchone() or [None])[0]
            self.say('task.left', 'task:%d' % n, room=room, turn=turn, steps=len(steps), unknown_step=any(s.get('state') == 'unknown' for s in steps), given_up=False)

    @safe
    def end(self): self.mind and self.mind.end(); self.desk.end()

    # ------------------------------------------------------------ the engine itself, and what the page asks (docs/ENGINE_PAGE.md)
    def wake(self):
        """In a thread, some seconds after the first page: the parts of the engine are read. No model is loaded."""
        try: self.mind = Mind(self)
        except Exception: self.desk.left['error'] += 1; traceback.print_exc()   # then the plain rules work alone

    def think(self, job, offered): return self.mind.think(job, offered) if self.mind else None

    def sums(self): c = list(self.desk.counts.values()); return sum(x['fired'] for x in c), sum(x['mended'] for x in c)

    def page(self, engine, wrong):
        """What this file answers of the action `engine`. enginelearn.py lays all parts together."""
        def rule(id, do):
            d = self.desk; mine = [r for r in d.rules() if id == r['id'] or id == r['group'] and not r['removed']]
            if not mine or id in self.E.GROUPS and do not in ('on', 'off'): raise wrong('There is no such rule.')
            for r in mine: d.remove(r['id']) if do == 'remove' else d.restore(r['id']) if do == 'restore' else d.pause(r['id'], do == 'off')
            self.arm(); return engine.view()
        engine.rule = rule; parts(engine)['view'].append(self.view); parts(engine)['made'].append(self.made)

    def view(self):
        d = self.desk; ends = lambda words, by: (by.join(words)[:1].upper() + by.join(words)[1:]).rstrip('.') + '.'
        rules = [dict(id=r['id'], group=r['group'], title=r['title'], notices=ends(r['reads'], ', '), may=ends(r['does'], '; '), model=r['model'] and bool(self.mind) and r['id'] in self.mind.passed, state='removed' if r['removed'] else 'on' if r['on'] else 'off') for r in d.rules()]
        fired, mended = (a - b for a, b in zip(self.sums(), self.before)); versions = None
        if self.mind and self.mind.brain: r = self.mind.brain.known['4b']; versions = [dict(id=r['sha256'][:12], name=r['engine'], at=None, state='active', note=r['quant'] or None)]
        lately = dict(since=self.began, noticed=max(0, fired), solved=max(0, mended), asked=self.questions, open=len(d.open) + len(d.questions), lines=[dict(at=v['at'], text=v['title'] + WENT[v['state']]) for v in d.seen_lately()])
        return dict(engine=self.mind.view() if self.mind else dict(BLANK), rules=rules, lately=lately, versions=versions, asks='replyout' in self.g or bool(self.mind) and any(n in self.mind.passed for n in ABROAD))   # replyonline.py asks an online model about an answer that did not come, and that is the same switch

    def made(self, turn, room):
        """What the repairs did for this answer. Only of answers since the app was opened."""
        t = self.turns.get(turn); t = t if t and t.room == room else None; open_ = any(v['turn'] == turn for v in self.desk.open.values())
        return dict(did=[dict(x) for x in t.did] if t else None, uncertain=['Whether a step of this message was done is not known.'] if open_ else [] if t else None)

    # ------------------------------------------------------------ for mend.py: looks. They are called in a thread of the repair
    def row(self, turn): return self.onmain(lambda: self.g['db'].execute('select t.response,t.active,t.room,t.kind,r.trashed from turns t join rooms r on r.id=t.room where t.id=?', (turn,)).fetchone()) if turn is not None else None
    def message_there(self, turn): return self.row(turn) is not None

    def answer_state(self, turn):
        r = self.row(turn); t = self.turns.get(turn); g = self.g
        if not r or r[4]: return 'gone'
        if not r[1]: return 'replaced'
        if t and t.p and t.p is g['job'] and not t.how or (g['agent'].run or {}).get('turn') == turn: return 'running'
        if r[0] is None and turn not in g['unsaved']: return 'none'
        how, text = t.how if t else '', r[0] if r[0] is not None else g['unsaved'][turn][0]
        if how in ('whole', 'limit', 'handed'): return 'whole'
        if how in ('stopped', 'empty', 'failed'): return how
        if how: return 'cut' if t.text.strip() else 'failed'
        if text.endswith('*Stopped before this answer was finished.*'): return 'cut'
        if text == 'Stopped or interrupted.': return 'stopped'
        return 'failed' if text.startswith(('Could not finish', 'Worker failed', 'Interrupted.', 'Render failed', 'The model could not start', ENDED)) else 'whole' if text.strip() else 'empty'

    def is_saved(self, turn):
        if turn is None: return not self.g['unsaved']
        if turn in self.g['unsaved']: return False
        r = self.row(turn); return None if not r else turn not in self.lost or ' '.join(self.lost[turn].split()) in ' '.join((r[0] or '').split())

    def js(self, code, wait=3):
        """What the page answers, or None if it does not within some seconds."""
        got, done = [], threading.Event()
        def back(v, error): got.append(None if error else v); done.set()
        self.g['AppHelper'].callAfter(self.g['view'].evaluateJavaScript_completionHandler_, code, back); done.wait(wait); return got[0] if got else None

    def on_page(self, turn):
        stands = self.g['drawings'].stands(turn) if turn is not None else None
        if stands is True: return 'shown'   # the page said so itself (enginepage.py)
        if stands is False and self.onmain(lambda: self.g['inview']([turn])[turn]) == 'here': return 'missing' if self.page_answers() else 'silent'   # it can be seen, and the page has not painted it
        v = self.js(LOOK % (turn or 0)); r = self.row(turn)
        if v is None: return 'silent'
        v = json.loads(v); open_ = self.g['store'].current
        if not v['page']: return 'silent'
        if turn is None: return 'shown' if v['room'] == open_ else 'missing'
        if not r: return None
        if r[2] != open_: return 'missing' if v['there'] and v['room'] != r[2] else 'elsewhere'   # drawn in a chat that is not its own
        return 'shown' if v['done'] and (v['chars'] or not (r[0] or '').strip()) else 'missing'

    def page_answers(self): v = self.js(LOOK % 0); return bool(v) and json.loads(v)['page'] and json.loads(v)['room'] is not None
    def engine_idle(self): g = self.g; return bool(g['warm'] and g['warm'].poll() is None and not g['job'] and not g['talk'])
    def leftovers(self): return pathlib.Path('watching').is_dir() + len(list(pathlib.Path('artifacts').glob('making-*')))
    def voice_listens(self): return bool(self.g['talk'] and self.g['talk']['state'] == 'listening')
    def limits(self, event):
        """The sentences of the person that may forbid something now: their messages in this chat, and the corrections that count for it. The oldest first. Raises if they cannot be read; then nothing is done."""
        g, room, learn = self.g, event.get('room'), self.g.get('learn')
        project, said = self.onmain(lambda: ((g['db'].execute('select project from rooms where id=?', (room,)).fetchone() or ('',))[0], [q for q, in g['db'].execute('select question from turns where room=? and active=1 order by slot,id', (room,)) if q])) if room is not None else ('', [])
        return [*(c['rule'] for c in (learn.mem.view('corrections') if learn else ()) if c['on'] and (c['scope'] not in ('task', 'chat', 'project') or c['place'] and c['place'] == (project if c['scope'] == 'project' else str(room)))), *said]

    def barred(self, name, event):
        """The sentence with which the person forbids this repair, or ''. Nothing is asked for one that neither deletes nor goes out nor starts anything again."""
        R = self.mind.R if self.mind else self.broker_(); acts = R.MENDS.get(name)
        if not acts: return ''
        try: return R.barred(R.limits(self.limits(event)), acts, None if 'delete' in acts else ())
        except Exception: return 'What you have forbidden cannot be read now.'

    @functools.cache
    def broker_(self): return types.SimpleNamespace(**runpy.run_path(str(HERE / 'broker.py')))

    def needed(self, event): return [] if self.page_answers() else ['reload_page']   # after errors that come again: what a look settles

    def online(self): return not self.g['flights'].refused('D3')   # whether there is a connection shows only when one is tried, and a download that finds none keeps what it has

    def engine_answers(self):
        """The test of the chosen model that Preferences has too. Heavy, so only after a press, and never beside an answer."""
        g = self.g; e = g['hub'].active() or {}
        if g['job'] or g['talk'] or not e.get('key') or not g['hub'].ENGINE['own'](e.get('runtime')): return None
        g['tested'].pop(e['key'], None); g['smoke'](e['key']); passed = g['tested'].get(e['key'])   # what the record says may be older than this test
        if passed: self.onmain(g['breaker'].worked); self.degraded = False
        return passed

    def can_resume(self, origin):
        g = self.g; busy = g['job'] or g['talk'] or g['measuring'] or g['agent'].busy() or g['quitting'].is_set()
        return not busy and (origin.startswith('task:') or bool(g['hub'].active()) and not g['hub'].trouble())

    def resumed(self, origin):
        g = self.g; n = int(origin.partition(':')[2]) if re.fullmatch(r'(?:room|task):\d+', origin) else None
        if origin.startswith('room:'): return self.onmain(lambda: g['store'].waits(n) is None)
        if origin.startswith('task:'): return bool(g['agent'].run)
        if origin.startswith('schedule:'): return self.onmain(lambda: bool(g['job']) and g['background'] is not None and g['background'][0] == (g['plans'].get(int(origin[9:])) or [0] * 4)[3])
        return not g['hub'].trouble()

    def service_answers(self, origin): v = self.g['serving']['running'](); return bool(v and v.get('port'))
    def model_state(self, origin):
        key = self.keys.get(origin); e = self.g['hub'].installed().get(key)
        if e and e.get('state') == 'READY' and self.g['tested'].get(key, True) is None: return 'none'   # its last test could not be made, so nothing is known anew
        return {'READY': 'ready', 'FAILED': 'failed', 'LOADING': 'working', 'SMOKE TEST': 'working', 'INSTALLED': 'none'}.get(e.get('state'), 'none') if e else 'gone'

    def download_state(self, origin):
        g = self.g; key = self.keys.get(origin); e = g['hub'].registry().get(key); e = e if isinstance(e, dict) else {}; state = e.get('state'); n = g['received'](key) if key else 0
        if not e: return 'gone', 0
        if state in ('INSTALLED', 'READY', 'LOADING', 'SMOKE TEST'): return 'whole', n
        if state == 'PAUSED': return ('paused' if e.get('held') or key != self.nudged and time.monotonic() > self.goes.get(key, 0) else 'failed'), n   # after a new start of ours it stays so until the server has answered
        if state == 'FAILED' and self.failed_at.get(key, 0) > self.goes.get(key, float('inf')) - 60: return 'ended', n   # it was started again by us, and since then it failed: right after the start the old state still stands there
        return 'moving' if key in g['downloads'] and state == 'DOWNLOADING' else 'failed', n

    def file_state(self, turn):
        s, r = self.answer_state(turn), self.onmain(lambda: self.g['db'].execute('select files from turns where id=?', (turn,)).fetchone())
        if s in ('gone', 'replaced'): return 'gone'
        if s == 'running': return 'working'
        made = [f for f in self.g['store'].records(r[0]) if isinstance(f, str) and f.startswith('Harbor-%d.' % turn)] if r else []
        return 'stopped' if s == 'stopped' else 'ready' if made and all(sound(pathlib.Path('artifacts') / f) for f in made) else 'failed'

    def effect_state(self, origin):
        """The journal of the gate knows of each step whether its end was seen. Where it does not, nobody knows, and the person is asked."""
        run, _, n = origin.partition(':')[2].partition('-'); j = self.g['agent'].journal
        if not run.isdigit() or not j or origin.startswith('call:'): return None   # its number counts the steps of the task, not those of the journal
        steps = [s for s in j.steps(int(run)) if not n or s['key'] == '%s-%s' % (run, n)]
        states = {s['state'] for s in steps}
        return None if not steps or 'unknown' in states else 'done' if 'verified' in states else 'not_done'

    # ------------------------------------------------------------ for mend.py: repairs
    def can(self, name, event):
        d = self.g['dev']; typed = self.g['typed']
        if name == 'reload_page' and d.terms and not getattr(self.here, 'person', False) and not event.get('kind', '').startswith('page.'): return False   # it would end what runs in the terminals of the person
        if name == 'reload_page': return not (d.unsaved or getattr(d, 'edited', 0) or any(text for text in typed.values()) and self.onmain(lambda: any(self.g['db'].execute('select temp from rooms where id=? and temp=1', (r,)).fetchone() for r in list(typed))))
        if name in ('continue_once', 'ask_again', 'shrink_context', 'restart_worker', 'retry_file') and event.get('turn') is not None: return self.own(event['turn'])
        return True

    def own(self, turn):
        """Whether a model that DENBOX runs on this Mac would answer this message now."""
        def look():
            g = self.g; r = g['db'].execute('select room from turns where id=?', (turn,)).fetchone()
            if not r: return False
            m = g['routes'].decide(r[0], g['routes'].kind(r[0], (), turn), g['hub'].active(), turn=turn, anyway=True); return bool(m['model']) and not m['why'] and bool(g['hub'].ENGINE['own'](m['model'].get('runtime')))
        return self.onmain(look)

    def newest(self, turn):
        """(id, room, question, pick) if this is the message a chat ends with, otherwise None."""
        r = self.g['db'].execute('select t.id,t.room,t.question,t.pick,t.slot,r.trashed from turns t join rooms r on r.id=t.room where t.id=? and t.active=1', (turn,)).fetchone()
        last = r and self.g['db'].execute('select max(slot) from turns where room=? and active=1', (r[1],)).fetchone()[0]
        return r[:4] if r and not r[5] and r[4] == last else None

    def begin(self, turn, parent, still, make, shorter=False):
        """Asks by itself, as a button of the page would. The new message is noted as coming from this repair. Returns its number, or False if it does not count any more."""
        g, person = self.g, getattr(self.here, 'person', False)
        def go():
            if still() is not True: return False
            row = self.newest(turn)
            if not row: raise self.M.NotDone('the chat went on')
            if g['job'] or g['talk'] or g['measuring'] or g['agent'].busy() or g['quitting'].is_set() or g['boot']['safe']: raise self.M.NotDone('busy')
            if g['breaker'].state == 'DEGRADED' and not person: raise self.M.NotDone('degraded')
            if not self.own(turn): raise self.M.NotDone('not here')
            if (lives := g.get('lives')) and not person and not lives.may_repair(turn): raise self.M.NotDone('spent')   # one try for a message, whoever asks for it
            store, here, really, x = g['store'], g['store'].current, g['send'], dict(make(row), action='ask', plain=1); room = row[1]
            try:
                self.here.parent = parent; store.current = room; g['send'] = (lambda v: really(v) if 'rows' in v or 'companion' in v else None) if room == here else (lambda v: None)
                if shorter: store.past, store.beyond = (lambda *a, **k: []), (lambda *a, **k: 1)   # the model gets this message alone, and the page says below the answer that older ones were left out
                try: g['delegate'].act(x)
                except Exception:
                    g['db'].rollback()
                    if '_stored' in x: g['db'].execute('update turns set response=? where id=? and response is null', ('The model could not start. Try regenerating this answer.', x['_stored'])); g['db'].commit()
                    raise
            finally:
                self.here.parent = None; store.current = here; g['send'] = really
                if shorter: vars(store).pop('past', None); vars(store).pop('beyond', None)
            if '_stored' not in x or not g['job']: raise self.M.NotDone('refused')
            if lives and not person: lives.spent.add(x['_stored'])
            if room != here: g['background'] = room, (g['db'].execute('select title from rooms where id=?', (room,)).fetchone() or [''])[0]; g['history']()
            return x['_stored']
        return self.onmain(go)

    def another(self, old, new):
        """Whether another model wrote the second answer than the first one, as both are noted with their answers. False if that is not known."""
        def look():
            by = []
            for i in (old, new):
                r = self.g['db'].execute('select stats from turns where id=?', (i,)).fetchone(); v = json.loads(r[0]) if r and r[0] else {}; by.append(v.get('key') or v.get('model'))
            return all(by) and by[0] != by[1]
        try: return bool(self.onmain(look))
        except Exception: return False

    def restarted(self, old, new):
        a, b = self.row(old), self.row(new); return bool(a and b and a[0] and b[0]) and a[1] == 1 and self.E.starts_over(a[0], b[0])   # an answer that was replaced stands there no more

    def ask_again(self, turn, parent, still, shorter): return self.begin(turn, parent, still, lambda row: dict(q=row[2], replace=turn), shorter)
    def make_file_again(self, turn, parent, still): return self.ask_again(turn, parent, still, False)

    def continue_answer(self, turn, parent, still):
        if self.answer_state(turn) in ('failed', 'none', 'empty'): return self.ask_again(turn, parent, still, False)   # there is nothing to go on from
        return self.begin(turn, parent, still, lambda row: dict(q=CONTINUE, made=1, **(dict(model=row[3]) if row[3] else {})))

    def end_worker(self, turn, still):
        """Ends the engine of this one answer and returns when it is saved. True also if it had ended already."""
        g = self.g
        def mark():
            t = self.turns.get(turn); p = g['job']
            if not t or t.how or t.p is None or t.p is not p: return t is not None and bool(t.how)
            if still() is not True or p in g['stopped'] or p is g['warm']: return False
            self.ended[p] = t.keep; return p
        p = self.onmain(mark)
        if p is True or p is False: return p
        g['quell'](p); end = time.monotonic() + 30
        while time.monotonic() < end:
            if self.turns[turn].how: return self.turns[turn].how != 'stopped'
            time.sleep(.05)
        return False

    def redraw(self, turn):
        """Sends the saved answer once more, to be drawn anew. The page draws in the same moment. False if it still does not stand there after two seconds, so that the next repair need not wait."""
        self.onmain(lambda: self.g['history'](turn))
        for _ in range(8):
            if self.on_page(turn) != 'missing': return True
            time.sleep(.25)
        return False

    def reload_page(self):
        def go(): g = self.g; g['keeptyped'](); g['dev'].shut(); g['view'].loadHTMLString_baseURL_(g['shown'][0], None)
        self.onmain(go); return True

    def save_answers(self, turn):
        """Tries what waits to be saved, and puts back the text of an answer that a last line without it had replaced. That line stays below it."""
        def go():
            g = self.g; g['keepanswers'](False)
            if turn in self.lost and turn not in g['unsaved'] and (r := g['db'].execute('select response,stats from turns where id=?', (turn,)).fetchone()):
                text = self.lost[turn] = g.get('releasedagain', lambda i, t: t)(turn, self.lost[turn])   # it was streamed, so it has not gone the way out that a whole answer goes
                g['putanswer'](turn, (text + ('\n\n*%s*' % ' '.join(r[0].replace('*', '').split()) if r[0] else ''), None, r[1])); g['history']()
        self.onmain(go); return True

    def occupied(self): g = self.g; return bool(g['job'] or g['talk'] or g['agent'].busy() or g['measuring'] or g['quitting'].is_set())

    def restart_engine(self):
        def go():
            g = self.g
            if self.occupied(): raise self.M.NotDone('busy')   # it would end what is being written
            g['restarted']()
        self.onmain(go); return True

    def free_engine(self): self.onmain(lambda: self.g['cool']() if self.engine_idle() else None); return True
    def clear_leftovers(self): self.onmain(lambda: None if self.g['job'] else self.g['sweep']()); return True

    def restart_voice(self, origin):
        """Only for a voice chat that was on and broke off, in the chat where it was. The microphone is never switched on for anything else."""
        def go():
            g, room, self.talkroom = self.g, self.talkroom, None
            if g['talk'] or room is None or room != g['store'].current: raise self.M.NotDone('not on')
            g['talkstart']()
        self.onmain(go); return True

    def restart_service(self, origin):
        if not self.wanted: return False
        import socket; port = self.wanted['port']
        with contextlib.suppress(OSError), socket.create_connection(('127.0.0.1', port), 1): raise self.M.NotDone('port', self.taken(port))
        self.g['serving']['begin'](port, self.wanted['context'], self.wanted['keep'], free=self.g['outlive']); return True

    def taken(self, port, tool='/usr/sbin/lsof'):
        """Who has this port, as far as macOS tells: it names only programs of the same person."""
        got = ''
        with contextlib.suppress(OSError, subprocess.SubprocessError): got = subprocess.run([tool, '-nP', '-iTCP:%d' % port, '-sTCP:LISTEN', '-Fc'], capture_output=True, text=True, timeout=5).stdout
        name = next((l[1:41] for l in got.splitlines() if l[:1] == 'c' and l[1:].isprintable()), ''); return 'Another program%s uses its port %d. Quit that program, or choose another port in Preferences, Local API.' % (', “%s”,' % name if name else '', port)

    def resume(self, origin, parent, still):
        g, person = self.g, getattr(self.here, 'person', False); n = int(origin.partition(':')[2]) if re.fullmatch(r'(?:room|task):\d+', origin) else None
        def go():
            if still() is not True: return False
            if origin.startswith('schedule:'):   # “Do it now” is a button, as in Preferences
                task = g['plans'].get(int(origin[9:])); room = task and task[3]
                if not task or not person or g['routes'].decide(room, 'chat', g['hub'].active(), anyway=True)['why']: raise self.M.NotDone('not possible')
                g['perform'](task, True); return True
            if not origin.startswith('task:'): g['answerwaiting'](); return True
            # “Go on” is a button; no rule resumes a task by itself
            r = g['db'].execute('select task,mode from agent_runs where id=?', (n,)).fetchone(); turn = g['store'].runs().get(n); room = turn and g['db'].execute('select room from turns where id=?', (turn,)).fetchone()[0]
            if not r or not person or room != g['store'].current: raise self.M.NotDone('another chat')
            g['agentask'](dict(op='start', args=dict(task=r[0], mode=r[1], resume=n, room=room))); return True
        return self.onmain(go)

    def resume_download(self, origin, still):
        g, key = self.g, self.keys.get(origin); d = g['downloads'].get(key)
        if d:   # it stands still: the connection is closed and opened anew, and what has arrived stays
            self.nudged = key; d.pause('paused')
            for _ in range(100):
                if key not in g['downloads']: break
                time.sleep(.1)
            else: return False
        def go():
            e = g['hub'].registry().get(key) or {}
            if still() is not True or e.get('held'): return False
            if e.get('state') in ('READY', 'INSTALLED'): g['hub'].update(key, state='FAILED', error='Its files are damaged. They are loaded again.')   # pressed: otherwise it counts as here already
            self.goes[key] = time.monotonic() + 60; g['modelhub'](dict(op='resume', key=key, goon=5)); return True
        try: return self.onmain(go)
        finally: self.nudged = None

    def test_model(self, origin):
        """The test loads the model, so it waits as long as somebody else uses the engine. Looked at right before it begins, whatever was so when the event came."""
        if self.onmain(self.occupied): return 'later'
        self.g['smoke'](self.keys.get(origin), again=True); return True

    def settled(self, origin, turn, choice):
        """What the person knows of an open step. The ledger (ledger.py) says what became of it: their answer is written there as their word, which proves nothing, and only then the step is no longer open here.
        “It was not done” settles nothing for what can have cost money: that is asked again, and a second one goes the way of the order itself."""
        if not origin.startswith(('step:', 'call:', 'task:')): return True
        NotDone = self.M.NotDone; rows = self.lines(origin)
        if rows is None: raise NotDone('which', 'I cannot tell which step of the record that is, so it stays open. Look at the task itself.')
        if choice and any(r['kind'] in ('order', 'payment', 'booking') for r in rows): raise NotDone('proof', 'Nothing proves that it was not done, so it stays open, and I do not do it again. Look at your orders or bookings there, or at your bank.')
        try: [self.g['ledger'].word(r['id'], 'no' if choice else 'yes') for r in rows]
        except Exception: raise NotDone('record', 'Your answer could not be written down, so the step stays open. Check the free space of this Mac, then answer again.')
        self.desk.known(origin, choice == 0); return True

    def lines(self, origin):
        """The lines of the ledger behind this step or task that are still open, [] if it was never written there, or None if nobody can tell which they are."""
        run, _, n = origin.partition(':')[2].partition('-'); led, j = self.g.get('ledger'), self.g['agent'].journal
        if not led or not run.isdigit(): return []
        try: rows = {r['id']: r for r in led.task(int(run))}; named = j.entries(int(run)) if j else {}
        except Exception: return None
        open_ = {i: r for i, r in rows.items() if r['state'] in self.g['LEDGER']['WENT']}
        if not n: return list(open_.values()) if all(i in rows for i in named.values()) else None
        key = '%s-%s' % (run, n)
        if key in named and not origin.startswith('call:'): return None if named[key] not in rows else [r for i, r in open_.items() if i == named[key]]
        # A call of a tool or a command has no line in the journal of the gate, and the line of a step can be damaged or gone. Then it is the one open line of its kind that no step names; if there are several, nobody can tell
        rest = [r for i, r in open_.items() if i not in named.values() and (r['kind'] in ('tool', 'command')) == origin.startswith('call:')]; return rest if len(rest) < 2 else None

    def stop_task(self, origin): g = self.g; self.onmain(lambda: g['agent'].stop() if g['agent'].run and origin == 'task:%d' % g['agent'].run['id'] else None); return True
    def task_over(self, origin): run = self.g['agent'].run; return not run or origin != 'task:%d' % run['id']


# ------------------------------------------------------------------ the built-in engine itself
KV, SPARE = 147456, 1 << 29      # bytes for each token, and what it works with (measured, docs/ENGINE_PACE.md)
LOADS = 20                       # seconds after Send in which an answer counts as beginning, if its program has not come
AGAIN, AWAY, DOUBT = 7 * 86400, 600, 620     # seconds after which the files are read in full again, and for which nobody was at the computer; and between two failures that only together count against an engine
LEAST = 3072                     # tokens with which it can still read a situation (the instructions alone take about 1,200)
PAGES = {'Models': 'Model', **{k: k for k in ('Diagnostics', 'Tools', 'Computer use', 'Voice', 'Performance', 'Local API', 'Privacy', 'Memory', 'Knowledge', 'Setup', 'General')}}   # as a sentence calls it, as settings() does
ARTICLES = dict(disk_full='disk-full', download_space='disk-full', download_lost='download-stopped', download_still='download-stopped', download_bad='model-damaged', model_memory='which-model', model_test='model-failed', model_damaged_yours='model-damaged', memory_short='slow', memory_critical='slow',
                slow='slow', ended_badly='ends-unexpectedly', unsaved='disk-full', typed_unsaved='data-folder', voice_yours='microphone', control_lost='computer-use', service_ended='local-api')   # rule: its article in help.json
OFF = (('cloud.consent', '0', ('feature.cloud',)), ('chat.web', 'Never', ('feature.web_search', 'feature.web_page')), ('comporder', 'Off', ('feature.compcontrol',)), ('knowledge', '0', ('feature.knowledge',)))   # setting, its value when the person switched it off, what is off then
ABROAD = ('file_failed', 'unknown_step')   # the rules whose trouble belongs to a message, so that an outside AI could be asked about it
SAFE = ('feature.mcp', 'feature.plugins', 'feature.skills', 'feature.schedule')   # off in safe mode
LIMITS = ('Nothing that may have happened already is done a second time.',)   # what the person has forbidden comes on top, in their own words (Mind.limits)
GOALS = {False: '%s. Which text under “quoted” tells the person what to do about it? If none does, leave it to the person.',   # nothing to press, so there is nothing to ask
         True: '%s. Which text under “quoted” tells the person what to do about it? If a repair fits better, ask the person with it as an option. If nothing fits, leave it to the person.'}
TRY = dict(goal='Say whether the window of the app reacts.', limits=[], event=dict(kind='app.test', seen={}), observations=[dict(n=1, what='the window of the app', value='It reacts.', age_s=0)],
           checks=[dict(n=201, what='The window reacts.')], left=dict(steps=1, seconds=30), may=['return_evidence', 'ask_user', 'stop'])   # its own small test: any decision in the right form will do


def steps(text, most=320):
    """What the person reads of a text: from the first step on if it has steps, and only whole sentences. ' …' where more follows."""
    s = text.partition('What to do: ')[2] or text
    if len(s) <= most: return s
    ends = [m.end() for m in re.finditer(r'(?<!\b\d)[.!?)](?= )', s[:most])]; return (s[:ends[-1]] if ends and ends[-1] > most // 3 else s[:most].rpartition(' ')[0].rstrip(',;:')) + ' …'


class Until:
    """Stop for one event, as brain.py asks for it: the repair does not count any more, or the engine has to make room."""
    def __init__(self, job): self.job, self.flag = job, threading.Event()
    def set(self): self.flag.set()
    def is_set(self): return self.flag.is_set() or not self.job.alive()
    def wait(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end and not self.is_set(): time.sleep(.1)
        return self.is_set()


class Reading(Until):
    """The same while a person reads what would go out, and until the answer is there: that time does not count for the repair, for as long as two cards may stand at most."""
    def __init__(self, until): self.until, self.at, self.left = until, time.monotonic(), 1500
    def set(self): self.until.set()
    def is_set(self):
        now = time.monotonic(); more = min(now - self.at, self.left); self.at = now; self.left -= more; self.until.job.began += more
        return self.until.is_set()


SUM = re.compile(r'\d\s*%|\d\s*[+*/×÷]\s*\d|\d\s+-\s+\d|\d.*\b(?:plus|minus|times|divided|percent|per|each|sum|total|altogether|weeks?|days?|months?)\b', re.I | re.S)


class Mind:
    """brain.py, broker.py, enginepace.py and enginefile.py for this app. The plain rules come first; it is asked only by think(), for an event that they could not settle. It never writes an answer and does no
    repair: it reads what is there, points to the place that helps, or names repairs of the rule that the person can press. Nothing of it is loaded before that, and it leaves as soon as the person's own model has work."""
    def __init__(self, care):
        g, load = care.g, lambda n: types.SimpleNamespace(**runpy.run_path(str(HERE / n)))
        self.care, self.g, self.one, self.now, self.brain, self.at, self.plan, self.guard, self.seen_at, self.book = care, g, threading.Lock(), None, None, None, None, threading.RLock(), 0, None
        self.B, self.F, self.P, self.X, self.R, self.C = map(load, ('brain.py', 'enginefile.py', 'enginepace.py', 'enginectx.py', 'broker.py', 'macpace.py')); self.ago = g['browse']['Person']()._ago
        self.aside_, self.rest = set(), 0
        self.pace, self.kept, self.job, self.size = self.P.Pace(time.monotonic, 'This Mac'), self.F.Kept('engine-kept', g['thismac']['clone']), None, (None, None)
        self.broker = self.R.Broker('.', self); threading.Thread(target=self.open, daemon=True).start()

    # ----- the files of the engine
    def open(self):
        """Which engine there is: the one of the app, the one kept from before an update, or none. The sizes, the small files in full, and what was found out about the model before."""
        try: v = re.match(r'llama\.cpp (\d+\.\d+\.\d+) ', pathlib.Path('denbox-runtime/llama/VERSION').read_text()); v = v and v[1]
        except OSError: v = None
        self.take(self.kept.use('engine', v or '0.0.0', self.failed, lambda at: self.B.barred('.', at['manifest']['models'][0]['sha256'], [p for p in at['models']['4b'].values() if p])))

    def mark(self, at):
        """What was proven or failed, as one sum: weights, adapter and instructions. Each of them alone can spoil the engine."""
        x = at['manifest']['models'][0]; words = at['items'].get('instructions') or 'engine/instructions.txt'
        return hashlib.sha256(json.dumps([x['sha256'], (x['adapter'] or {}).get('sha256'), self.F.digest(words)]).encode()).hexdigest()

    def signs(self, at): return dict(engine=self.mark(at), stamp=self.B.stamp([p for p in at['models']['4b'].values() if p]))

    def failed(self, at):
        """Whether exactly these files were tried here twice and did not work. It holds over a new start of the app, until other files lie there or a week has passed."""
        try: return self.mark(at) in self.aside_ or self.noted('fails', self.signs(at)) is not None
        except (OSError, KeyError, TypeError, AttributeError): return False

    def noted(self, name, now):
        """How many seconds ago this was written down of exactly these files, within the last week, or None."""
        return max((time.time() - x['at'] for x in self.B.record('.').get(name) or [] if {k: x.get(k) for k in now} == now and 0 <= time.time() - x['at'] < AGAIN), default=None)

    def fell(self, at, form):
        """These files did not work, twice in a row. What the engine writes in the wrong form counts at once. An end counts only if the same happened some minutes ago or longer: macOS ends programs too when memory is short.
        True if it is certain."""
        with contextlib.suppress(OSError):
            now = self.signs(at); before = self.noted('doubts', now); sure = form or before is not None and before >= DOUBT
            if sure or before is None: name = 'fails' if sure else 'doubts'; self.write(**{name: [*(self.B.record('.').get(name) or [])[-7:], dict(now, at=time.time())]})
            return sure
        return False

    def write(self, **more):
        with contextlib.suppress(OSError): self.B._put(pathlib.Path(self.B.RECORD), dict(self.B.record('.'), **more))

    def take(self, at):
        with self.guard:
            if not at['ok'] and at['kind'] != 'absent' and (at['kind'] != 'missing' or self.g['health'].bundle()): self.care.say('model.damaged', 'engine', ours=True, inner=True, whole=at['kind'] == 'fails')   # one sentence. The source has the description of the engine but not its model, and that is no damage
            if not at['ok']: self.brain, self.at = None, at; return
            now = lambda: dict(system='mac', online=self.care.online(), off=self.off(), also=[]); context = self.X.Context(self.X.Book(None if at['kept'] else at['items'].get('abilities') or None), now)   # what was remembered (enginelearn.Learn.helped) is not given to the model: it did not help it
            self.passed = tuple(at['manifest']['models'][0].get('passed') or ()); self.book = context; self.brain = self.B.Brain('.', pathlib.Path(at['path']).parent, pace=self.room, build=context.build); self.at = at
            context.now = lambda was=context.now: dict(was(), lacks=self.lacks(), **self.ruled())   # what is not possible now, and what the person ruled out, is not offered

    def proven(self):
        """After an update the engine has to give one decision of its own before it is trusted; then it is kept for the time after the next update. One that is damaged, or that fails twice,
        gives way to the kept one in the same moment. False if none works here."""
        if time.monotonic() < self.rest: return False
        while self.brain:
            at, brain = self.at, self.brain; mark, had = self.mark(at), brain.record().get('worked')
            for _ in range(2):   # an engine that ended once by itself is no bad one
                v = True if brain.here() is None and had == mark else brain.decide(dict(TRY), time.monotonic() + 60, self.now)
                if v or v.kind not in ('broken', 'format') or brain.bad.get('4b'): break
            if v:
                if v is not True: self.write(worked=mark)
                if not at['kept'] and at['kind'] == 'ok' and self.aside != mark: self.aside = mark; threading.Thread(target=self.kept.keep, args=('engine', at['manifest']), daemon=True).start()   # once in a run of the app; at once over if it was done before
                return True
            if v.kind not in ('broken', 'format') or v.took.get('unread'): return False   # stopped, too late, no room, or a file that cannot be read now: that says nothing about the engine
            if not brain.bad.get('4b'):
                self.numbers(); hard = (self.pace.numbers.get('pressure') or (None,))[0]
                if v.kind == 'broken' and hard not in (None, 'normal'): return False   # memory is short: whoever ends now says nothing about itself
                if not self.fell(at, v.kind == 'format'):
                    if at['kept'] or not self.kept.look()['ok']: brain.leave(); self.rest = time.monotonic() + DOUBT; return False   # nothing else is there: once more after some minutes
                    self.aside_.add(mark)   # until the next start
            brain.leave(); self.open()
            if self.brain and self.at['path'] == at['path']: return False   # nothing else is there
        return False

    def settle(self):
        """After the files were read in full: if they are damaged, the one before is taken from now on."""
        if self.brain and self.brain.bad.get('4b'): self.leave(); self.open()

    def due(self, now):
        """Whether it is time to read the files again. Quick, for the timer of the app."""
        if not self.brain or self.job or self.one.locked() or self.brain.checking or self.brain.here() is not None: return False
        at = self.brain.checked(); return at is None or not at <= now < at + AGAIN

    def review(self, now):
        """Reads the files of the engine in full now and then, so that damage of the disk is found before the engine is needed. Only while nobody is at the computer and it has mains power. In a thread. True if it began."""
        g = self.g; busy = lambda: bool(g['job'] or g['talk'] or g['measuring'] or g['agent'].busy() or g['quitting'].is_set() or time.monotonic() < self.begins)
        if not self.due(now) or busy() or (self.ago() or 0) < AWAY: return False
        self.numbers(); n = self.pace.numbers
        if (n.get('plugged') or (None,))[0] is not True or not ((n.get('idle') or (0,))[0] or 0) >= AWAY: return False
        self.brain.review(lambda: busy() or (self.ago() or 0) < 5, self.settle); return True

    # ----- when it may work
    def numbers(self):
        self.pace.see(**self.C.numbers(self.g['perf'], self.ago, self.g['link'].mb())); self.seen_at = time.monotonic()

    def room(self, level, gb):
        """The word of the pace for brain.py: (whether it may load now, why not, tokens). In the thread of the work."""
        self.own(); self.numbers(); r = self.brain.known[level]; size = sum(n for _, n, _ in self.brain.files(level))
        job = self.P.Job('engine', fixed=size + SPARE, each=KV, context=r['context'], least=min(LEAST, r['context'])); (self.pace.rest if self.brain.p else self.pace.over)('engine'); self.plan = p = self.pace.start('engine', job); self.planned = time.monotonic()
        return p.ok, p.why, p.context

    def own(self, begins=False):
        """What the person's own model does now. Any thread: only looks. begins: its program starts in this moment."""
        g = self.g; work = g['job'] or g['agent'].busy() or g['measuring']; self.begins = 0 if work else time.monotonic() + LOADS if begins else self.begins; begins = time.monotonic() < self.begins   # from Send until its program runs
        m = g['hub'].active() or {}; here = bool(m) and bool(g['hub'].ENGINE['own'](m.get('runtime'))); local = here or m.get('runtime') in ('ollama', 'lmstudio'); need = None
        state = 'loading' if begins else 'talking' if g['talk'] else 'answering' if work else 'idle' if g['warm'] and g['warm'].poll() is None else 'none'
        if state != 'none' and here: need = self.takes(m)
        if state in ('idle', 'none') and self.care.wanted:   # the service for other programs may have a model loaded, too
            with contextlib.suppress(Exception):
                if l := (self.g['serving']['running']() or {}).get('loaded'): state, need, local = 'answering' if l.get('answering') else 'idle' if state == 'none' else state, (l.get('memory') or 0) + (need or 0) or None, True
        self.pace.own(state, need, local)

    def takes(self, m):
        """Bytes that this model takes at most, or None if that is not known. Worked out once for a model."""
        if self.size[0] != m.get('key'):
            self.size = m.get('key'), None
            with contextlib.suppress(Exception): who, n = self.g['hub'].ENGINE['need'](m); self.size = m.get('key'), None if who.startswith(self.g['hub'].UNKNOWN) else int(n * 2 ** 30)
        return self.size[1]

    def obey(self):
        """What the pace says to a loaded engine, at once. One that computes while it should rest is ended: it would give no sign before it has read everything, and to load it again costs half a second."""
        if not self.job: return
        for order in self.pace.watch().values():
            if order.do in ('leave', 'end') or order.do == 'rest' and self.one.locked(): self.leave()

    def busy(self, begins=False):
        """The person's model begins, loads or ends. Called on the main thread: ends the engine there and then if it has to go."""
        if begins: self.pace.go()   # the person started something again
        if self.brain and (self.job or begins): self.own(begins); self.obey()

    def stop(self):
        """The person pressed Stop: nothing of the engine goes on, and nothing begins until they start something again."""
        self.pace.stop(); self.obey(); self.now and self.now.set()

    def leave(self):
        if self.now: self.now.set()
        if self.brain: self.brain.leave()
        self.over()

    def over(self): self.pace.over('engine'); self.job = None

    def tick(self):
        """While it is loaded, every few seconds from the timer of Care: rests, leaves, or ends after a minute without work. True while it needs the timer."""
        if not self.brain or not self.job: return False
        if time.monotonic() - self.seen_at > 5: self.seen_at = time.monotonic(); threading.Thread(target=self.numbers, daemon=True).start()
        self.own(); self.obey()
        if self.job and not self.brain.tick() and not self.one.locked(): self.over()
        return bool(self.job)

    def end(self):
        if self.now: self.now.set()
        if self.brain: self.brain.close()

    # ----- one event
    def think(self, job, offered):
        """For mend.py, in the thread of a repair, after the plain way did not settle it. The outcome is what the repair saw, never what the engine says."""
        if not self.brain or not self.one.acquire(blocking=False): return None
        try:
            if self.g['job'] or self.g['quitting'].is_set() or not job.alive(): return None
            self.now, self.offered, self.repairing, e = Until(job), offered, job, {k: job.event.get(k) for k in ('id', 'kind', 'origin', 'revision', 'room', 'turn')}; here = list(self.care.texts.get(e['origin']) or ())
            e.update(seen=dict(job.event.get('seen') or {}), may=[*(r['name'] for r in offered), 'task_progress', 'model_ready', 'look_in_documents'])
            can = any(r.can(e) for r in self.repairs(e).values())
            if not here and not can and not (e['turn'] is None and self.documents(e)): return None   # nothing to read and nothing to choose from, so no model is loaded for it
            if (more := self.known(job, {n for n, r in self.repairs(e).items() if r.can(e)})): job.more = more; self.care.here.small = True; self.done = dict(state='known', proven=False, trace=[], used=dict(decisions=0, seconds=0, levels=[]), added=True); return None
            if not can and not self.points: return None   # all it could do is point to a text
            if job.rule['id'] not in self.passed: return None   # it has not shown yet that it helps with this: the buttons and the sentence of the rule stand
            self.asks = not here and e['room'] is not None
            if self.asks: here = self.asked(e['room'])
            self.words = ' '.join(q['text'] for q in here)[:600]
            if not (can or any(not x.get('own') for x in self.context(e, GOALS[can] % job.rule['title'])) or self.documents(e) or self.broker.gap(e) or self.broker.consults(e)): return None   # nothing that it could point to: no model is loaded for that
            self.job = True; self.g['AppHelper'].callAfter(self.care.arm)
            if not self.proven(): return None
            v = self.brain.solve(e, GOALS[can] % job.rule['title'], LIMITS, self.broker, self.now, known=self.look(), here=[dict(q, own=True) for q in here], task=self.words if self.asks else job.rule['title'], may=[k for k in self.B.OWN if (can or k != 'ask_user') and (self.points or k != 'return_evidence')])
            if v['state'] == 'refused' and v.get('kind') == 'closed' or v['state'] == 'evidence' and not self.points: self.care.desk.left['pointed'] += 1
            self.settle(); job.more = self.adds(v, {q['text'] for q in here}, e['may']); self.care.here.small = bool(job.more); self.done = dict(state=v['state'], proven=v['proven'], trace=v['trace'], used=v['used'], added=bool(job.more)); return None
        except Exception: self.care.desk.left['error'] += 1; traceback.print_exc()   # the sentence of the rule stands
        finally:
            self.now = None
            if self.brain and self.brain.state()['state'] == 'loaded': self.pace.ready('engine'); self.pace.rest('engine')
            else: self.over()
            self.one.release(); self.g['AppHelper'].callAfter(self.care.arm)

    parts = 6   # of the help and the memory, for one event
    def sums(self, event): return self.asks and bool(SUM.search(self.words))   # only a question of the person can hold something to work out
    done, begins, aside, words, asks, passed, repairing = None, 0, None, '', False, (), None
    points = False   # whether a text that the engine points to may count. Not in this version, for no rule: a passage about another edition or an old one looks right too often (docs/ENGINE.md). Nothing in the app switches it on; tests of what stands behind it do

    def adds(self, v, mine, may):
        """What the person sees of a decision: a place in a text, with its source, or buttons in the words of the app. The words of the engine itself are never shown."""
        if v['state'] == 'ask': names = [n for n in dict.fromkeys(v['does']) if n in may]; return ('', [(self.care.M.LABELS.get(n, n.replace('_', ' ').capitalize()), n) for n in names] + [('Leave it as it is', '')]) if names else None
        found = [r for r in v.get('refs') or () if self.points and v['state'] == 'evidence' and r.get('text')]; q = next((r for r in found if r['text'] not in mine), None) or next((r for r in found if not r['from'].startswith('your ')), None)
        if q and (page := re.search(r'“(Preferences, [^:”]+): ', q['from'])): return 'This may help: %s.' % page[1], []   # its text is a list of words to search by
        return ('This may help. From %s: “%s”' % (q['from'], steps(' '.join(q['text'].split()))), []) if q else None

    def asked(self, room):
        """The question that came again, and its last answer. What stands in a temporary chat is for its own model only."""
        r = self.care.onmain(lambda: self.g['db'].execute('select t.question,t.response from turns t join rooms r on r.id=t.room where t.room=? and coalesce(r.temp,0)=0 and t.active=1 and t.response is not null order by t.slot desc limit 1', (room,)).fetchone())
        return [{'from': w, 'text': str(t)[:600], 'private': True} for w, t in zip(('your question', 'your last answer to it'), r or ()) if t]

    def tools(self): return dict(app=self.g['VERSION'], tools={r['name']: '1' for r in self.offered})

    def known(self, job, can):
        """What the person pressed before for this kind of trouble, and what was then seen to work, is offered again at once: no model is loaded for it. Nothing is done before the press."""
        learn = self.g.get('learn'); names = [n for _, n in learn.ways(job.rule['id'], self.tools()) if n in can] if learn else []
        return ('', [(self.care.M.LABELS.get(n, n.replace('_', ' ').capitalize()), n) for n in names] + [('Leave it as it is', '')]) if names else None

    def pressed(self, rule, name, outcome):
        """How a repair ended that the person pressed for a rule in which the engine may help."""
        learn = self.g.get('learn'); now = dict(app=self.g['VERSION'], tools={name: '1'})
        if learn and rule['wants_model'] and not rule['then']['offer'] and name in rule['may'] and outcome in ('mended', 'failed', 'unknown'): learn.pressed(rule['id'], rule['title'], name, outcome, now)

    def look(self):
        """What the app sees of itself, as facts for the engine: numbers, and yes or no."""
        c = self.care; say = lambda what, v: dict(what=what, value=v, age_s=0); r = self.pace.numbers
        return [say('the window of the app', 'It reacts and shows a chat.' if c.page_answers() else 'It does not react.'), say('an answer is being written', bool(self.g['job'])), say('a model of the person is loaded and unused', c.engine_idle()), say('files left half made', c.leftovers()),
                say('memory pressure', (r.get('pressure') or (None,))[0] or 'not known')]

    # ----- help from outside, for broker.py: enginelearn.py looks at the switch of the person and the rules of the chat, shows the exact words and asks. Without a yes nothing goes out, and an answer is a proposal
    ledger = property(lambda self: self.g.get('ledger'), doc='What became of every step that changes something (ledger.py). broker.py writes there and keeps no record of its own.')
    def consults(self, event): learn = self.g.get('learn'); return learn is not None and learn.asks(event)
    def consult(self, event, draft, stop=None): return self.g['learn'].advise(event, draft, Reading(self.now or stop))
    @property
    def research(self):
        """Not there while nothing may be looked up for the event of now, so that the engine is not offered it."""
        learn, job = self.g.get('learn'), self.repairing; return (lambda event, question, stop=None: learn.look_up(event, question, Reading(self.now or stop))) if learn is not None and job and learn.looks(job.event) else None

    def gap(self, event):
        """The question for the web: general words of what the program wrote, as specialist.public finds them. No names, places or numbers."""
        rows = self.care.texts.get(event.get('origin')); return self.g['learn'].parts.S.public(dict(message=rows[-1]['text'], want='error')) if rows and self.research else None

    # ----- the host of broker.py. What is not here is not offered: no form, no window of another app
    def current(self, event): return self.repairing.alive()
    def allow(self, permission, event, name, mark): return permission == 'documents'   # nothing else that asks for a permission is offered here
    def online(self): return self.care.online()
    def limits(self, event): return self.care.limits(event)
    def model(self): m = self.g['hub'].active() or {}; return m.get('key'), m
    def ruled(self):
        """What does not count for the event at hand: dict(forbids: effects that the person ruled out everywhere, in the words of broker.VERBS, refused: {way of a message: why it does not work now}). A limit for one place only is looked at by the broker, which knows the place of a step.
        If the limits cannot be read, everything that does something is ruled out. This only keeps it out of the list: that nothing forbidden is done is up to the broker, each time anew."""
        job = self.repairing
        if not job: return {}
        try: forbids = {a for l in self.R.limits(self.limits(job.event)) if not l['places'] for a in l['acts']}
        except Exception: forbids = set(self.R.VERBS)
        why = ''
        with contextlib.suppress(Exception): why = self.care.onmain(self.g['compno'])
        return dict(forbids=sorted(forbids), refused=dict(act=why, window=why) if why else {})
    def lacks(self):
        """{permission or condition: ''} that is surely not there now, in the words of the registry (needs and before in .engineering/abilities.py). What cannot be known here, or is only a matter of choosing another model, is not in it; it says so itself when it is tried."""
        out = set()
        with contextlib.suppress(Exception):
            key, m = self.model(); can = self.g['hub'].TESTED['look'](key, m)['can'] if key else {}; own = m.get('runtime') in ('bundled', 'llama')
            out |= {'model', 'sees', 'tools_model'} if not key else {k for k, no in dict(model=can.get('text') is False, sees=own and can.get('picture') is not True, tools_model=not (can.get('controls') or can.get('commands'))).items() if no}
        with contextlib.suppress(Exception): out |= {name for kind, name in (('png', 'picture_engine'), ('mp4', 'video_engine')) if kind in self.g['store'].cannot}
        with contextlib.suppress(Exception): out |= {'microphone'} if self.g['store'].prefs.get('perm.microphone') in ('denied', 'restricted') else set()
        with contextlib.suppress(Exception): out |= {k for k, switch in (('research', 'research'), ('abroad', 'outside')) if not self.g['learn'].may(switch)}
        if not (pathlib.Path('speech/bin/python').exists() and pathlib.Path('whisper').exists()): out.add('speech_engine')
        return dict.fromkeys(sorted(out), '')
    def shown(self, event):
        t = event.get('turn'); return None if t is None else {'shown': True, 'missing': False}.get(self.care.on_page(t))
    def context(self, event, goal):
        """What the help says. What worked before is not among it: if it is possible now, it stands there as a button already (known). Once a program wrote something, only its words lead to a text of the help: the name of the rule fits every failure of its kind, so a text found by it says nothing about this one."""
        if not self.book: return []
        if self.words and not self.asks: known = self.X.article(self.words); rows = self.book.context(dict(event, kind='', seen={}), '' if known == '' else self.words, least=1 if known else 2)
        else: rows = self.book.context(event, ' '.join((goal.partition('.')[0], self.words)))
        return [dict(x, **{'from': ('the help, “%s”' if x['kind'] == 'help' else 'the list of what DENBOX AI can do, “%s”') % re.split(r': (?=[^:]*$)', x['about'])[0][:90]}) for x in rows]

    def off(self):
        """What is switched off now, by the ids of engine/abilities.json, so that nothing is said to the engine as if it were there. What was never set up is not switched off."""
        said = self.g['store'].prefs.get; job = self.repairing
        return [n for key, value, names in OFF if said(key) == value and not (key == 'knowledge' and job and self.documents(job.event)) for n in names] + list(SAFE if self.g['boot']['safe'] else ())   # an assistant brings its own documents

    def documents(self, event):
        """The search over the documents that this chat may use, or None. The same rule as for a question: those of its assistant, or all if Knowledge is switched on."""
        room = event.get('room')
        if room is None: return None
        def which():
            g = self.g; r = g['db'].execute('select assistant,local from rooms where id=? and trashed=0', (room,)).fetchone(); helper = r and g['store'].assistant(r[0]); own = helper and helper['docs']
            return None if not r or r[1] == 'case' or helper and helper['docs'] is None or not (own or g['store'].prefs.get('knowledge') == '1') else (list(own) if own else None,)
        docs = self.care.onmain(which)
        if not docs: return None
        def search(words, most):
            db = self.g['know'].connect()
            try: return [dict(name=p['name'], page=p['page'], text=p['text'], added=p['added']) for p in self.g['know'].search(db, words, most, docs[0])]
            finally: db.close()
        return search

    def repairs(self, event):
        """Those of mend.py that the rule allows and that have something to do. The engine only names them: a press of the person begins one, and mend.py looks before and after."""
        c = self.care; return {r['name']: types.SimpleNamespace(can=c.mender.all[r['name']].can, do=None, proof=None, outside=False, about=r['about']) for r in self.offered if c.useful(r['name'], event)}

    # ----- for the page
    def view(self):
        at, b = self.at, self.brain; none = dict(state='unknown', why=None, model=None, bytes=None, memory=None, context=None, deep=None, revision=None)
        if at is None: return none
        if not b: return dict(none, state='missing' if at['kind'] in ('absent', 'missing') else 'broken', why=at['say'])
        s, r, d = b.state(), b.known['4b'], b.known.get('8b'); state = {'working': 'working', 'loaded': 'resting', 'resting': 'resting', 'not_here': 'missing'}.get(s['state'], 'broken'); why = s['says'] or None
        if state == 'resting' and s['checking']: state = 'checking'
        elif state == 'resting' and time.monotonic() < self.rest: state, why = 'broken', 'It ended by itself. It is tried again in some minutes.'
        elif state == 'resting' and not self.job and self.plan and not self.plan.ok and time.monotonic() - self.planned < 60: state, why = 'waiting', self.plan.why + ' ' + self.plan.again
        if at['kept'] and not why: why = at['say']
        return dict(state=state, why=why, model=r['engine'], bytes=r['bytes'], memory=int(s['needs_gb'] * 2 ** 30), context=self.plan.context if self.plan and self.plan.ok else r['context'], deep=d and dict(name=d['engine'], bytes=d['bytes'], here=s['stronger']), revision=r['revision'] or None)
