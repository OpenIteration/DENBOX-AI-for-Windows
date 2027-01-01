"""Gets a model for this PC: download, check of every byte, a test answer, and then it answers.

It begins when the person presses the button, or when a question waits while there is no model at all; then pick.py names the model that suits this PC. Never otherwise.
What speaks against a start by itself is in against(): after Cancel, or after a model was deleted, only a press begins it, and a connection that Windows calls metered
needs a press, too. When Windows does not know what a connection costs, it counts as free, as Microsoft advises (learn.microsoft.com, How to manage metered network cost constraints).
A chosen model that is missing or damaged is named and never replaced.

One download at a time, of a pinned file: its address holds the exact revision, and its size and SHA-256 are here in the program and not taken from the site. It goes on
by itself after a lost connection, after the PC slept and after a restart, from the bytes that are here. Pause, Cancel and a problem that a person has to solve keep
it still. Over a metered connection it waits for another one. When there is no memory for the test answer, it waits for that.
What happened so far stands in download.json in the data folder; the files are in models/."""
import contextlib, errno, hashlib, http.client, json, os, random, re, secrets, shutil, ssl, stat, sys, threading, time, urllib.error, urllib.parse, urllib.request

import backends, engine, enginefile, guard, hardware, hub, memory, online, pick, places

RECORD, FOLDER = 'download.json', 'models'
WAIT, AWAKE, AGAIN = 1, 5, 20   # seconds: the first wait for a connection, which doubles; until a test answer that the sleep of the PC ended is tried again; until something that was in the way is looked at again
LEAVE = 1 << 30   # bytes that stay free while it runs, so that chats and typed text can still be saved
GONE = 'The file of this model is not where it was. Download it again.'
LEAVING = 'The file of the model is still being deleted. Try again in a moment.'
OTHER = 'Another AI model was begun already. Go on with that one, or cancel it first.'
CHANGED = 'The file on Hugging Face is not the one this version of DENBOX AI knows, so it was stopped and nothing was installed.'
FULL = 'The disk is almost full. What was received is kept: free some space, then go on.'
UNNOTED = 'Nothing can be written to the disk. Free some space; then it goes on by itself.'
DAMAGED = 'The file did not arrive as its publisher made it, so it was removed. Try again.'
DEAR = 'Windows says that this connection costs by use or is limited (a metered connection).'
COSTS = DEAR + ' Press the button again to download %s over it, or change to another network first.'
PRESS = 'A message does not start a download. Press the button to get this model, or choose another one under More choices.'
CAREFUL = f'A download that starts by itself leaves {pick.KEEP >> 30} GB of storage free, and there is less here.'
HELLO = [dict(role='user', content='Say hello in one short sentence.')]


class Problem(ValueError):
    """The text is for the person, who has to do something."""


class Tight(Exception):
    """There is no memory for the test answer now. It is tried again when there is."""


class Lost(Exception):
    """No connection, or a busy server. It is tried again. `wait`: the seconds that the server asked for."""
    def __init__(self, why='', wait=0): super().__init__(why); self.wait = wait


class Follow(urllib.request.HTTPRedirectHandler):
    """The file itself lies on Hugging Face's file servers. No other place is asked, and only over HTTPS."""
    def redirect_request(self, req, fp, code, msg, headers, to):
        u = urllib.parse.urlsplit(to)
        if u.scheme != 'https' or not re.fullmatch(r'(.+\.)?(huggingface\.co|hf\.co)', u.hostname or ''): raise Problem('Hugging Face sent DENBOX AI to another address, so nothing was downloaded from there.')
        return super().redirect_request(req, fp, code, msg, headers, to)


opener = online.Opener(Follow, way='D3')
key = lambda m: m['repo'].replace('/', '__') + '--' + m['name'] + '@' + m['commit'][:12]   # as the Mac names a variant
file = lambda m: os.path.join(FOLDER, m['name'] + '.gguf')
part = lambda m: file(m) + '.part'
by_key = lambda k: next((m for m in backends.MODELS if key(m) == k), None)
same = lambda path: os.path.normcase(os.path.realpath(path))
there = lambda m: size(file(m)) == m['size']   # it is downloaded
gb = lambda n: f'{n / 2 ** 30:.2f} GB'


def size(path):
    """0 when it is not there. One look: between two of them, the finished file gets its name."""
    try: there = os.stat(path)
    except (OSError, ValueError): return 0
    return there.st_size if stat.S_ISREG(there.st_mode) else 0


def written():
    try:
        with open(RECORD, encoding='utf-8') as f: r = json.load(f)
    except (OSError, ValueError, RecursionError): return {}
    return r if isinstance(r, dict) else {}


def record():
    r = written()
    return r if by_key(r.get('key')) and r.get('state') in ('DOWNLOADING', 'PAUSED', 'FAILED', 'INSTALLED', 'CANCELED') else {}


def failed():
    """The models that are here and did not pass their test on this PC. Only smaller ones are offered then."""
    bad = written().get('bad')
    return [m for m in backends.MODELS if key(m) in (bad if isinstance(bad, list) else []) and there(m)]


def begun():
    """The same, but only what is not canceled."""
    r = record()
    return {} if r.get('state') == 'CANCELED' else r


def sweep():
    """After Cancel nothing half stays. The note stays, so that nothing begins again by itself. What another program has open goes at the next start."""
    for m in backends.MODELS:
        with contextlib.suppress(OSError): os.remove(part(m))


def names():
    """Whether the record of the chosen model names one that was downloaded here. It goes with that model, and not with the chats."""
    try:
        with open(backends.ACTIVE, encoding='utf-8') as f: return same(json.load(f)['path']) in {same(file(m)) for m in backends.MODELS}
    except (OSError, ValueError, KeyError, TypeError, RecursionError): return False


def deleted():
    """After the person has removed all models with "Remove data". It counts like Cancel: no question brings them back by itself."""
    with open(RECORD, 'w', encoding='utf-8') as f: json.dump(dict(key=key(backends.MODELS[0]), state='CANCELED', deleted=True), f)
    if names(): backends.forget()   # the file is closed by now: Windows does not replace an open one


class Download:
    """`later`: hands a function to the first thread of the service, which sends the page what that returns. `loaded`: the model in memory, loaded.py."""

    def __init__(self, later, loaded):
        self.later, self.loaded, self.lock = later, loaded, threading.Lock()
        self.thread, self.stop, self.now = None, threading.Event(), {}
        self.asked = self.warned = False   # that this connection costs by use: the page says it beside its button; the person was told after a press
        self.paid, self.yes, self.dear = False, threading.Event(), False   # the person wants it all the same; wakes the download that waits for that; it waits
        self.wrong = ''   # why a start by itself did not work
        self.timer = None
        self.m = backends.MODELS[0]   # the model it is about, see about()
        self.model, self.testing, self.resting, self.closed = None, False, False, False   # `resting`: the test answer was ended by us
        self.leaving = False   # the file is being deleted
        self.stop.dropped = False   # whether the end was Cancel; it belongs to one download, because the next one may begin before that has ended

    # ---- on the first thread

    def about(self):
        """The model that was begun, or the one for this PC."""
        if not self.testing and not self.running(): self.m = by_key(record().get('key')) if begun() else self.fitting() or self.m
        return self.m

    def fitting(self, skip=(), pc=None):
        """The model for this PC. After one has failed, or is left out, only smaller ones."""
        out = [*failed(), *skip]
        left = [m for m in backends.MODELS if all(m['size'] < o['size'] for o in out)]
        return pick.best(left, pc or pick.readings(disk=shutil.disk_usage('.').free))[0] if left else None

    def note(self, by=None, **what):
        """Writes down what happened, or forgets it when nothing is given. `failed`: whether self.m did not pass its test. `by`: from the download, whose word does not
        count any more when this is set, because the person has said something else since. Returns whether it counted."""
        with self.lock:
            if by and by.is_set(): return False
            bad = {key(m) for m in failed()}
            if (now := what.pop('failed', None)) is not None: bad = bad | {key(self.m)} if now else bad - {key(self.m)}
            new = (record() | dict(key=key(self.m)) | what if what else {}) | (dict(bad=sorted(bad)) if bad else {})
            if 'bad' in new and not bad: del new['bad']
            if not new:
                if os.path.lexists(RECORD): os.remove(RECORD)
                return True
            text, new = json.dumps(new), f'{RECORD}.{secrets.token_hex(4)}.tmp'
            try:
                with open(new, 'x', encoding='utf-8') as f: f.write(text); f.flush(); os.fsync(f.fileno())
                places.patient(os.replace, new, RECORD)   # another thread may be reading it, and Windows then waits for it to be closed
            finally:
                if os.path.lexists(new): os.remove(new)
        return True

    def running(self): return bool(self.thread and self.thread.is_alive())

    def act(self, op, x):
        """What a button asks. Returns more for the answer to the page."""
        r, wanted = begun(), by_key(x.get('key'))
        if self.leaving and op in ('download', 'resume', 'check', 'remove'): raise Problem(LEAVING)
        if op == 'resume' and self.dear and self.running() and not self.stop.is_set():   # "Go on anyway"
            self.paid = True
            self.note(state='DOWNLOADING', held=False, paid=True, error=None)
            self.yes.set()
            return {}
        ending = self.running() and self.stop.is_set()   # after Cancel or Pause it may wait up to 20 seconds for an answer of the site. The same model can begin again all the same, see begin()
        if ending and (op in ('check', 'remove') or op == 'download' and x.get('repo') != self.m['repo']): raise Problem('The last download is still ending. Try again in half a minute.')
        if op in ('download', 'resume', 'check', 'remove') and (self.running() and not ending or self.testing): raise Problem('The AI model is already on its way. Wait until it is ready, or pause it.')
        if op == 'download':
            m = next((m for m in backends.MODELS if x.get('repo') == m['repo'] and x.get('commit') in (None, m['commit']) and x.get('variant') in (None, m['name'] + '.gguf')), None)
            if not m: raise Problem(f'This version of DENBOX AI can download only {" and ".join(m["name"] for m in backends.MODELS)}. Other models follow when they have passed their tests on Windows.')
            if r and r['key'] != key(m) and not there(by_key(r['key'])): raise Problem(OTHER)
            self.m = m
        elif op == 'resume' and not r: raise Problem('There is nothing to go on with. Download the model again.')
        if op in ('download', 'resume'):
            if op == 'resume': self.about()
            dear = not there(self.m) and bool(hardware.known(hardware.metered))   # a press on a free network is no yes for the phone later
            paid = bool(r.get('paid')) or dear and bool(self.warned or self.asked and (op == 'resume' or x.get('first')))
            if dear and not paid:
                self.warned = True   # the next press is the yes
                raise Problem(COSTS % gb(self.m['size'] - size(part(self.m))))
            self.start(paid)
            return dict(key=key(self.m), size=self.m['size'])
        if op == 'pause':
            self.halt()
            if self.running() and self.stop.dropped: return {}   # Cancel is final, also while its download is still ending
            if self.running() or r.get('state') in ('DOWNLOADING', 'FAILED'): self.note(state='PAUSED', held=True, error=None)
            if self.running(): self.tell('PAUSED')   # at once, because the same model can go on at once; the site may be silent for 20 seconds more
        elif op in ('cancel', 'discard'):
            self.stop.dropped, self.warned = True, False   # before halt(), because the download reads it at its end
            self.halt()
            if r.get('state') != 'INSTALLED':   # written down at once, also when nothing has begun yet: the app may be closed before the download has ended
                self.m = self.about()
                self.note(state='CANCELED', held=False, paid=False, cut=0, error=None, deleted=False)
                if self.running(): self.tell('CANCELED')   # at once, as after Pause. Its own thread sweeps, because it may still have the file open, and says so again
                else: sweep()
        elif op == 'check':
            m = wanted or self.about()
            if not there(m): raise Problem(GONE)
            if r and r['key'] != key(m) and not there(by_key(r['key'])): raise Problem(OTHER)
            self.m = m
            self.note(state='INSTALLED', cut=0, error=None)
            self.test()
        return {}

    def halt(self):
        self.stop.set()
        self.yes.set()

    def start(self, paid):
        """Begins to download self.m, or says what is in the way."""
        if hub.barred(): raise Problem(hub.SWITCHED_OFF)
        if not (guard.APP / backends.ENGINES['llama-cpu']['program']).is_file(): raise Problem('This copy of DENBOX AI has no model engine, so a model would be of no use.')
        m, free = self.m, shutil.disk_usage('.').free
        if not there(m) and (need := m['size'] - size(part(m)) + hub.SPARE) > free: raise Problem(f'Not enough free disk space for the AI model: {gb(need)} needed, with 2 GB in reserve, and {gb(free)} are free.')
        pc = pick.readings(disk=free)
        self.note(state='DOWNLOADING', held=False, paid=paid, cut=0, error=None, deleted=False, because=pick.because(pc) if self.fitting(pc=pc) is m else None)
        self.wrong = ''
        self.begin()

    def against(self, o):
        """Why a question that waits does not begin the download `o` of offer() by itself, as the word that the page has a sentence for (firstrun.js, autoSay). '' when nothing speaks against it."""
        if record().get('state') == 'CANCELED': return 'deleted' if record().get('deleted') else 'off'
        if any(there(m) for m in backends.MODELS): return 'have'
        if os.path.lexists(backends.ACTIVE): return 'away'   # one was chosen, and it is missing or damaged, or its program does not answer or was disconnected
        if not o or o['short'] or o['doubt'] or o['careful']: return 'room'
        if enginefile.look(guard.APP / backends.OWN[0])['ok']: return 'engine'   # DENBOX works without a download, as on the Mac. A model for the chat is chosen by a press; the built-in engine never answers there
        if self.wrong: return 'error'
        return 'dear' if hardware.known(hardware.metered) else ''

    def alone(self):
        """A question waits. Begins the download when nothing speaks against it. Returns whether it has begun."""
        if self.closed or self.running() or self.testing or begun() or self.against(self.offer()): return False
        try: self.start(False)
        except Problem as e:
            self.wrong = str(e)
            return False
        return True

    def may_change(self): return not self.running() and not self.testing and not begun() and self.against(self.offer()) in ('', 'dear', 'room')   # by itself, so it is worth looking again

    def go_on(self):
        """What was begun goes on by itself: at a start of the app, after the PC slept, and when there is memory again. After two test answers that ended the app it waits for a press."""
        r = begun()
        if self.closed or self.running() or self.testing: return
        if not r:
            if record(): sweep()   # the app was closed right after Cancel
            return
        self.about()
        if r['state'] == 'DOWNLOADING': self.begin()
        elif self.goes(r):
            try: tight = r.get('error') and there(self.m) and not self.room()[0]
            except (backends.EngineError, places.Refused): tight = True   # another program holds the file, say: not now
            if tight: self.soon(AGAIN)
            else: self.test()

    def goes(self, r): return r.get('state') == 'DOWNLOADING' or r.get('state') == 'INSTALLED' and r.get('cut', 0) < 2

    def room(self):
        """(how much of a chat the model could use now, what to tell the person)."""
        return memory.plan(memory.look(places.usual(backends.model(os.path.abspath(file(self.m))))), self.loaded.holds())

    def soon(self, seconds):
        if self.timer: self.timer.cancel()
        self.timer = threading.Timer(seconds, lambda: self.later(lambda: self.go_on() or []))
        self.timer.daemon = True
        self.timer.start()

    def begin(self):
        before, self.stop, self.dear, self.paid = self.thread, threading.Event(), False, bool(record().get('paid'))
        self.stop.dropped = False
        self.yes.clear()
        self.now = dict(done=size(part(self.m)), total=self.m['size'])
        self.thread = threading.Thread(target=self.run, args=(self.stop, before), daemon=True)
        self.thread.start()

    def rest(self):
        """Before the PC sleeps, and at the end: the test answer ends. The download lives through a sleep."""
        self.resting = True
        if model := self.model: model.close()

    def close(self):
        """What is here stays, and the note says that it goes on at the next start."""
        self.closed = True
        self.rest()
        if self.testing: self.note(cut=0)   # an end in order is no sign that the load has ended the app
        self.halt()
        if self.timer: self.timer.cancel()
        if self.running(): self.thread.join(1)

    def entry(self, m, r):
        """What the page shows about one of our models. `r`: the record, when it is about this one."""
        out = dict(key=key(m), repo=m['repo'], commit=m['commit'], variant=m['name'], size=m['size'], license=m['license'], runtime='llama', kind='text', error=r.get('error'))
        if there(m): out |= dict(installed=os.path.getmtime(file(m)), state='LOADING' if self.testing and self.m is m else r['state'] if r else 'FAILED' if m in failed() else 'READY')
        if r.get('broken'): out['broken'] = True
        return out

    def listing(self, v):
        """Adds what the page shows about the download to its list of models."""
        r = begun()
        if r or not v['active']: self.about()
        m = self.m
        mine, busy = self.entry(m, r), self.running() and r.get('state') == 'DOWNLOADING'
        have = [self.entry(o, r if o is m else {}) for o in backends.MODELS if there(o)]
        if v['active']:
            at = same(self.chosen())
            if ours := next((e for e in have if at == same(file(by_key(e['key'])))), None): v = v | dict(active=ours, installed=[])
        v = v | dict(installed=[*v['installed'], *have], short={n: o['say'] for o in backends.MODELS for n in (o['name'], o['repo'].split('/')[-1])})
        if there(m): pass
        elif busy: v = v | dict(downloads=[dict(key=key(m), state='DOWNLOADING', **self.now)])
        elif r: v = v | dict(paused=[mine | dict(state=r['state'])])
        if v['active']: return v | dict(first=None, easy=None, bare=False, dear='', auto=None)
        dear, first = DEAR if hardware.known(hardware.metered) else '', None
        if dear: self.asked = True   # the page says it beside its button, so that press is the yes
        if r:
            first = mine | dict(state='LOADING' if self.testing else 'PAUSED' if self.dear and busy else r['state'], total=m['size'], done=size(part(m)), goes=bool(self.goes(r)), dear=DEAR if self.dear and busy else '', because=r.get('because'))
        easy = self.offer([m] if first and first.get('state') == 'INSTALLED' and first['error'] else ())
        why = self.against(easy)
        if why == 'engine': why, easy = 'room', easy | dict(careful=PRESS, soon=False)   # the page of this version has no sentence for that word yet, and shows this one
        return v | dict(first=first, easy=easy, dear=dear, auto=dict(why=why, lost=False, busy=False, error=self.wrong), bare=not os.path.lexists(backends.ACTIVE))   # `bare`: nothing was ever chosen

    def offer(self, skip=()):
        """The model behind the one button for somebody who has none, or None. Known here; nobody is asked. After one has failed its test on this PC, or while
        there is no memory for it, a smaller one is offered. `doubt`: what speaks against it; `careful`: only against a start by itself. `soon`: only the storage is short, so with a question that
        waits it begins by itself once there is enough; `larger`: the one that comes instead when there is room for it by then."""
        free = shutil.disk_usage('.').free
        pc = pick.readings(disk=free)
        m = self.fitting(skip, pc)
        if not m: return None
        had = size(part(m))
        less = m['size'] - had
        def later(disk):
            """The model that would begin by itself with this much storage, or None."""
            at = pc | dict(disk=disk)
            o = self.fitting(skip, at)
            return o if o and not pick.best([o], at, size(part(o)))[1] else None
        short = 0 if there(m) else max(0, less + hub.SPARE - free)
        soon, large = bool(short) and later(m['size'] + pick.KEEP) is m, later(1 << 60) if short else None
        return dict(repo=m['repo'], say=m['say'], licence=m['licence'], about=m['size'], doubt=pick.best([m], pc | (dict(disk=None) if there(m) else {}), had)[1], short=short, soon=soon, larger=dict(say=large['say'], about=large['size']) if large and large is not m else None, careful='' if there(m) or less + pick.KEEP <= free else CAREFUL,
                    because=pick.because(pc), smaller=bool(failed() or skip), need=round(pick.need(m) / pick.GB, 1))

    def choices(self):
        """What the page shows under "More choices": for every purpose the models, the one for this PC first, with honest words, and what it was chosen by."""
        pc, first = pick.readings(cards=True), self.fitting()
        why = dict(everyday='', documents='It loses the thread in long texts, and it takes in only the beginning of a long file.', coding='It can write short pieces of code, with mistakes.')
        def one(m, i):
            doubt = 'It did not pass its test on this PC.' if m in failed() else pick.best([m], pc | (dict(disk=None) if there(m) else {}), size(part(m)))[1]
            return dict(repo=m['repo'], say=m['say'], licence=m['licence'], about=m['size'], doubt=doubt, short=0 if there(m) else max(0, m['size'] - size(part(m)) + hub.SPARE - shutil.disk_usage('.').free), need=round(pick.need(m) / pick.GB, 1),
                        name=m['name'], tier='small', kind='text', why=m['note'] if i == 'everyday' else why[i], tested='It is tried on this PC before it is used.',
                        memory=f'This PC has {pick.told(pc)}. The model needs about {pick.need(m) / pick.GB:.1f} GB of memory while answering (estimate).')
        order = sorted(backends.MODELS, key=lambda m: (m is not first, -m['size']))
        return dict(chip=pick.told(pc), purposes=[dict(id=i, label=label, options=[one(m, i) for m in order] if i in why else []) for i, label in (('everyday', 'Everyday questions'), ('documents', 'My documents'), ('coding', 'Coding'), ('own', 'I have a model already'))])

    def chosen(self):
        try: entry = backends.chosen('text')
        except backends.EngineError: return ''
        if 'path' not in entry: return entry['runtime']   # a model in another program is a choice, too
        try: return places.usual(entry['path'])
        except backends.EngineError: return ''

    def use(self, m):
        if self.leaving: raise Problem(LEAVING)
        if not there(m): raise Problem(GONE)
        backends.write(dict(runtime='llama-cpu', path=places.usual(backends.model(os.path.abspath(file(m))))))   # its bytes are compared before every load

    def remove(self, m, done):
        """Deletes the downloaded file. On the thread of the model, because the file is held as long as it is loaded."""
        if (self.listing(backends.listing())['active'] or {}).get('key') == key(m): backends.forget()
        if begun().get('key', key(m)) == key(m):
            self.m = m
            self.note(state='CANCELED', error=None, cut=0, failed=False, deleted=True)   # a question that waits does not bring it back
        self.leaving = True
        def go():
            try:
                self.loaded.unload()
                if os.path.lexists(file(m)): places.patient(os.remove, file(m))
                self.later(done)
            except OSError: self.later(lambda: done('The model is not used any more, but its file could not be deleted. Another program may have it open.'))
            finally: self.leaving = False
        self.loaded.do(go)

    # ---- on a thread of its own: the download

    def tell(self, state, by=None, **more):
        """`by`: from the download, as in note(): what it still says after Cancel or Pause does not reach the page."""
        page, stop = dict(modelProgress=dict(key=key(self.m), state=state, **self.now | more)), self.stop
        self.later(lambda: [] if by and by.is_set() or self.stop is not stop else [page])

    def run(self, stop, before=None):
        """After `stop` it writes nothing down and leaves what is here as it is."""
        here = False
        if before: before.join()   # two never have the file open, and what Cancel takes away is gone before the next one looks for it
        try:
            os.makedirs(FOLDER, exist_ok=True)
            if not there(self.m):
                self.fetch(stop)
                if stop.is_set(): return
                self.tell('VERIFYING', stop)
                whole = self.whole(stop)
                if stop.is_set(): return
                if not whole:
                    os.remove(part(self.m))
                    raise Problem(DAMAGED)
                self.put(stop)
            here = self.note(by=stop, state='INSTALLED', cut=0, error=None)
            if here:
                self.testing = True   # from here on, or a removal could come between the download and its test answer
                self.later(lambda: self.test() or [])
        except Problem as e: self.fail(stop, str(e))
        except OSError as e:
            self.fail(stop, FULL if e.errno in (errno.ENOSPC, errno.EDQUOT) or getattr(e, 'winerror', 0) in (39, 112) else 'Windows did not allow writing the file of the model. Check the disk, then go on.')
        except Exception as e:
            print('download:', type(e).__name__, file=sys.stderr, flush=True)
            self.fail(stop, 'The download stopped because of an error in DENBOX AI. What was received is kept.')
        finally:
            if stop.is_set() and not here:
                if stop.dropped: sweep()
                if self.stop is stop:   # otherwise the next one has begun, and the page shows that
                    self.now = dict(done=size(part(self.m)), total=self.m['size'])   # what is really here, not the last number that was shown
                    if not self.closed: self.tell('CANCELED' if stop.dropped else 'PAUSED')

    def fail(self, stop, why):
        try:
            if not self.note(by=stop, state='FAILED', error=why): return
        except OSError: pass   # the disk may be full; at the next start it goes on by itself
        self.tell('FAILED', stop, message=why)

    def fetch(self, stop):
        """Until every byte is here, however long the connection is gone."""
        url = f'{hub.HUB}/{self.m["repo"]}/resolve/{self.m["commit"]}/{self.m["name"]}.gguf'
        if size(part(self.m)) > self.m['size']: os.remove(part(self.m))
        tries, marks = 0, []
        while not stop.is_set() and (start := size(part(self.m))) < self.m['size']:
            while not self.paid and hardware.known(hardware.metered) and not stop.is_set():   # also when it came back over another network. It waits for a third one, or for a press
                self.now = dict(done=start, total=self.m['size'])
                self.dear = True
                self.tell('PAUSED', stop, dear=DEAR)
                self.yes.wait(AGAIN)
            if stop.is_set(): return
            self.dear = False
            lost, asked = True, 0
            try: self.take(url, start, stop, marks)
            except Lost as e: lost, asked = str(e) or True, e.wait
            except (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError, ssl.SSLError): pass
            if stop.is_set() or size(part(self.m)) >= self.m['size']: return
            tries = 0 if size(part(self.m)) > start else tries + 1   # it came further, so the waiting starts small again
            marks.clear()
            self.now = dict(done=size(part(self.m)), total=self.m['size'])
            self.tell('DOWNLOADING', stop, lost=lost)
            stop.wait(max(asked, min(60, WAIT * (2 ** min(tries, 6) + random.random()))))

    def take(self, url, start, stop, marks):
        if hub.barred(): raise Problem(hub.SWITCHED_OFF)   # also what an earlier start of the app has begun
        headers = {'User-Agent': 'DENBOX-AI/1.0 (model hub)'} | ({'Range': f'bytes={start}-'} if start else {})
        try: r = opener.open(urllib.request.Request(url, headers=headers), timeout=20)
        except online.Refused as e: raise Problem(str(e)) from None   # trying again does not help, and "no connection" would be wrong
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                said = (e.headers.get('Retry-After') if e.headers else None) or ''
                wait = min(int(said), 3600) if said.isascii() and said.isdigit() else 0
                raise Lost('Hugging Face is busy at the moment.' + (f' It asks to be left alone for {-(-wait // 60)} minutes, so it goes on after that.' if wait > 60 else ''), wait) from None
            raise Problem(CHANGED if e.code in (404, 416) else f'Hugging Face answered {e.code}. Try again later.') from None
        except OSError: raise Lost from None   # the network, not the disk: it goes on by itself
        with r:
            if start and r.status == 206:
                m = re.fullmatch(r'bytes (\d+)-\d+/(\d+)', r.headers.get('Content-Range') or '')
                if not m or int(m[2]) != self.m['size']: raise Problem(CHANGED)
                if int(m[1]) != start: raise Lost
            else:
                start, whole = 0, r.headers.get('Content-Length')   # it sent the file from its beginning
                if whole and whole != str(self.m['size']): raise Problem(CHANGED)
            if stop.is_set(): return   # said while the site was asked: what is here is not touched
            shown = 0
            with open(part(self.m), 'r+b' if start else 'wb') as out:
                out.seek(start)
                out.truncate()
                while not stop.is_set():
                    try: piece = r.read1(1 << 20)   # what is there now, so that Pause and the numbers do not wait
                    except OSError: raise Lost from None
                    if not piece: break
                    if out.tell() + len(piece) > self.m['size']: raise Problem(CHANGED)
                    out.write(piece)
                    now = time.monotonic()
                    if now - shown < .4: continue
                    if shutil.disk_usage(FOLDER).free < LEAVE: raise Problem(FULL)
                    shown, done = now, out.tell()
                    marks[:] = [m for m in marks if now - m[0] < 30] + [(now, done)]   # speed and time left come from the last half minute, and only after five seconds
                    took = now - marks[0][0]
                    speed = (done - marks[0][1]) / took if took >= 5 else 0
                    self.now = dict(done=done, total=self.m['size'])
                    self.tell('DOWNLOADING', stop, speed=speed or None, eta=(self.m['size'] - done) / speed if speed else None)

    def whole(self, stop):
        """Whether what is here is the pinned file, byte for byte."""
        self.now = dict(done=self.m['size'], total=self.m['size'])
        sha = hashlib.sha256()
        with open(part(self.m), 'rb') as f:
            while (piece := f.read(1 << 22)) and not stop.is_set(): sha.update(piece)
        return sha.hexdigest() == self.m['sha256']

    def put(self, stop):
        """Gives the checked file its name. A virus scanner may hold a new file for a moment."""
        for n in range(6):
            try: return os.replace(part(self.m), file(self.m))
            except PermissionError:
                if n == 5 or stop.wait(1): raise

    # ---- the test answer: asked for on the first thread, done on the thread of the model

    def test(self):
        if self.closed: return
        self.testing, self.resting = True, False
        try: self.note(cut=record().get('cut', 0) + 1, broken=False)   # `cut` stays when the load should end the whole app
        except OSError as e:   # without the note, a load that ends the app would do so at every start
            print('download:', type(e).__name__, file=sys.stderr, flush=True)
            self.testing = False
            self.tell('INSTALLED', message=UNNOTED)
            self.soon(AGAIN)
            return
        self.tell('LOADING')
        self.loaded.do(self.answer)

    def answer(self):
        why, tight, broken = '', False, False
        try:
            path = places.usual(backends.model(os.path.abspath(file(self.m))))
            context, said = self.room()
            if not context:
                total = (hardware.known(hardware.memory) or {}).get('total')
                raise backends.EngineError(said) if total is not None and pick.need(self.m) > total else Tight(said.split(' Close other programs')[0])
            self.model = guard.Model(path, context)
            if self.resting: raise engine.Stopped
            self.model, _ = self.loaded.get(path, context, lambda text: None, self.model)
            if not ''.join(s.text for s in self.model.stream(HELLO, 40) if not s.thought).strip(): why = 'It gave no usable answer.'
        except engine.Stopped: why = 'It was stopped.'
        except Tight as e: why, tight = str(e), True
        except (engine.EngineError, backends.EngineError, places.Refused) as e: why, broken = str(e), str(e) in (guard.NOT_MADE, guard.NOT_OPENED, engine.NO_ENGINE, engine.MISSING)
        except Exception as e:
            print('download:', type(e).__name__, file=sys.stderr, flush=True)
            why = 'The model engine failed.'
        self.model, ended = None, self.resting
        if why or ended: self.loaded.unload()
        self.later(lambda: self.tested(why, ended, tight, broken))

    def tested(self, why, ended, tight, broken):
        self.testing = False
        if ended:   # the PC goes to sleep, or the app ends: that says nothing about the model
            if not self.closed:
                self.note(cut=0)
                self.soon(AWAKE)
            return []
        if tight:
            self.note(state='INSTALLED', error=why, cut=0)
            self.soon(AGAIN)
            return [dict(modelProgress=dict(key=key(self.m), state='INSTALLED', message=why, tight=True))]
        if broken:   # something of the app or of Windows is in the way: that says nothing about the model, so it is not marked and no smaller one is offered for it
            self.note(state='INSTALLED', error=why, cut=0, broken=True)
            return [dict(modelProgress=dict(key=key(self.m), state='INSTALLED', message=why, broken=True))]
        if why:
            self.note(state='FAILED', error=why, failed=True)
            return [dict(modelProgress=dict(key=key(self.m), state='FAILED', message=why))]
        if not self.chosen(): self.use(self.m)   # a choice made by hand is never replaced
        self.note(failed=False)
        return [dict(modelProgress=dict(key=key(self.m), state='READY'))]
