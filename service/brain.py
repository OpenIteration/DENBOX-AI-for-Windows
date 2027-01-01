"""The engine that belongs to DENBOX itself (docs/ENGINE.md). It is not the model the person talks to: it has its own record, process, key and window, never reads or changes which model was
chosen, and never writes an answer. It gets one situation made of facts, and gives back exactly one decision of a closed list, by the numbers of this very request. What a decision may do is
decided elsewhere (broker.py, gate.py and the desks). Shared by all systems: folders, clocks and the word about memory are given from outside.

Levels: 0 plain code (events.py, broker.py), without any model; 1 the 4B; 2 the 8B, for one step; 3 a service outside, only through what the host gives; 4 one question to the person."""
import collections, contextlib, hashlib, json, os, pathlib, queue, re, runpy, signal, subprocess, sys, threading, time

HERE = pathlib.Path(__file__).resolve().parent
RECORD, MANIFEST, TEXT = 'system-engine.json', 'manifest.json', HERE / 'engine/instructions.txt'
GB = 2 ** 30
WINDOW = 4096              # tokens of request and decision together
MOST, ANSWER = 3000, 700   # tokens of one request at most, and of one decision
KV = 147456                # bytes of memory for each token of the window: 36 layers with 8 heads of 128 numbers, twice, two bytes each. The same for 4B and 8B
REST, FALLS = 60, 3        # seconds without work after which the engine ends; how often it may break in ten minutes before it stays off
STEPS, SECONDS = 6, 90     # decisions and time for one event
LEVELS = ('4b', '8b')
KINDS = ('observe', 'request_context', 'return_evidence', 'propose_tool', 'run_workflow', 'request_research', 'request_deep', 'verify', 'recover', 'ask_user', 'wait', 'stop', 'complete')
OWN = ('propose_tool', 'return_evidence', 'ask_user', 'stop')   # what is left to the engine in the app: it proposes, points to what answers, asks, or leaves it to the person. Looking, waiting, proving, repairs and workflows are decided by rules (docs/ENGINE.md)
LEAVE = 'Leave it as it is'
REASONS = ('not_needed', 'not_allowed', 'not_possible', 'unknown_outcome', 'person')
CALM = ('network', 'permission', 'support', 'memory', 'busy')   # thinking harder does not help against these, so they never count as a failed attempt


def _of(name, kept={}):
    if name not in kept: kept[name] = runpy.run_path(str(HERE / name))
    return kept[name]


class Decision(dict):
    """One checked decision. took: dict(seconds, tokens, speed, read, tries, level, load). request: what it was made for."""
    took = {}; request = None


RESTS = 'The built-in engine ended by itself several times, so it stays off for some minutes.'


class Refusal:
    """No decision. kind: not_here, busy, memory, broken, format, stopped, late or closed (it wanted something that is never open to it here). says: words for a person. took['unread']: nothing was learned about the engine, because its file could not be read or no program could be started now."""
    SAYS = dict(not_here='The built-in engine is not in this copy of DENBOX AI.', busy='The built-in engine is busy with something else.', memory='There is not enough free memory for the built-in engine now.', broken='The built-in engine does not work now.',
                format='The built-in engine gave no usable decision.', stopped='Stopped.', late='The built-in engine was not ready in time.', closed='The built-in engine pointed to a text. That does not count in this version.')
    def __init__(self, kind, says='', **took): self.kind, self.says, self.took = kind, says or self.SAYS[kind], took
    def __bool__(self): return False
    def __repr__(self): return 'Refusal(%s)' % self.kind


class Bad(Exception):
    """What the engine wrote is no decision. The words are for the engine."""


class _No(Exception): "Carries the Refusal."


LONG = 'What is to be done and what must not be done are too long for the built-in engine. Say it shorter.'


# ---- the form of a decision
def _form(do, **more): return dict(type='object', properties=dict(v=dict(const=2), do=dict(const=do), **more), required=['v', 'do', *more], additionalProperties=False)
def _text(most=240): return dict(type='string', minLength=1, maxLength=most)
def _have(request, *lists): return [x['n'] for k in lists for x in request.get(k) or [] if x.get('n') is not None]   # the words that the event is about have no number: nobody is pointed to what they wrote themselves


def forms(request):
    """The forms of every decision that is possible for this request: the kinds under `may`, each only if there is something to use it on. What has no form can be neither written nor read.
    tools[].args: {input: a small JSON schema}, all needed. tools[].effect ('none', 'local' or 'outside', not shown to the engine): a tool that only looks and needs no input is for `observe`, all others for `propose_tool`."""
    may = request.get('may', KINDS); facts, checks, tools = _have(request, 'observations', 'quoted'), _have(request, 'checks'), request.get('tools') or []; every = _have(request, 'observations', 'quoted', 'tools', 'repairs', 'workflows', 'context', 'checks')
    if len(set(every)) < len(every): raise ValueError('One number stands for two things.')
    looks = lambda t: not t['args'] and t.get('effect', 'none') == 'none'; one = lambda ns: dict(enum=ns); say = _text(); out = []
    if look := [t['n'] for t in tools if looks(t)]: out.append(_form('observe', tool=one(look), why=say))
    if items := _have(request, 'context'): out.append(_form('request_context', item=one(items)))
    if facts: out.append(_form('return_evidence', refs=dict(type='array', items=one(facts), minItems=1, maxItems=len(facts), uniqueItems=True), say=say))
    if checks: out += [_form('propose_tool', tool=dict(const=t['n']), args=dict(type='object', properties=t['args'], required=list(t['args']), additionalProperties=False), expect=one(checks)) for t in tools if not looks(t)]
    if flows := _have(request, 'workflows'): out.append(_form('run_workflow', workflow=one(flows)))
    out += [_form('request_research', question=_text(120)), _form('request_deep', why=say)]
    if checks: out.append(_form('verify', check=one(checks)))
    if mends := _have(request, 'repairs'): out.append(_form('recover', repair=one(mends)))
    pressed = [str(x['about'])[:240] for k in ('repairs', 'workflows') for x in request.get(k) or []] if not {'recover', 'run_workflow'} & set(may) else []   # then the buttons have the words of the app, and each is one of its repairs or workflows
    buttons = list(dict.fromkeys([*pressed[:7], LEAVE])); out.append(_form('ask_user', question=say, options=dict(type='array', items=dict(enum=buttons), minItems=0, maxItems=4) if pressed else dict(type='array', items=_text(), minItems=0, maxItems=4, uniqueItems=True)))
    if checks: out.append(_form('wait', seconds=dict(type='integer', minimum=1, maximum=60), check=one(checks)))
    out.append(_form('stop', reason=one(list(request.get('reasons') or REASONS)), say=say))
    if checks: out.append(_form('complete', check=one(checks), say=say))
    return [f for f in out if f['properties']['do']['const'] in may]


def _kinds(all_): return list(dict.fromkeys(f['properties']['do']['const'] for f in all_))


def grammar(request):
    """The forms as the engine is held to them while it writes."""
    out = []
    for f in _of('turn.py')['sent'](forms(request)):
        two = f['properties'].get('options')   # one possible answer alone is no question, but one button is an offer
        out += [f] if not two else [dict(f, properties=dict(f['properties'], options=o)) for o in (dict(const=[]), dict(two, minItems=1 if 'enum' in two['items'] else 2))]
    return dict(anyOf=out)


def read(text, request):
    """The decision in an answer of the engine, or Bad. Nothing is put right: a name twice, a field too many, a number that was not offered or a cut end is no decision. (turn.py takes off a fence around it, as everywhere.)"""
    T = _of('turn.py'); all_ = forms(request); text = text if isinstance(text, str) else ''
    do = re.search(r'"do"\s*:\s*"([a-z_]{1,30})"', text); mine = [f for f in all_ if do and f['properties']['do']['const'] == do[1]]
    if not mine: raise Bad('There is no decision of this kind now. Possible: %s.' % ', '.join(_kinds(all_)))
    if do[1] == 'propose_tool':
        n = re.search(r'"tool"\s*:\s*(\d{1,6})(?![\d.eE])', text); mine = [f for f in mine if n and f['properties']['tool']['const'] == int(n[1])]
        if not mine: raise Bad('No tool with this number is offered for that.')
    try: v = T['strict'](text, mine[0]); json.dumps(v, ensure_ascii=False).encode('utf-8')
    except T['Bad'] as e: raise Bad(str(e))
    except UnicodeEncodeError: raise Bad('That holds signs that are no text.')
    if do[1] == 'ask_user':   # a button that is named twice is one button; the grammar cannot keep the engine from it
        if 'enum' in mine[0]['properties']['options']['items']: v['options'] = list(dict.fromkeys(v['options']))
        elif len(v['options']) == 1: raise Bad('Give no options, or 2 to 4.')
    if do[1] == 'wait' and not 1 <= v['seconds'] <= 60: raise Bad('“seconds” must be from 1 to 60.')
    if do[1] == 'propose_tool':   # what turn.py does not look at
        for k, f in mine[0]['properties']['args']['properties'].items():
            if type(v['args'][k]) is int and not f.get('minimum', v['args'][k]) <= v['args'][k] <= f.get('maximum', v['args'][k]): raise Bad('“%s” is outside what is possible.' % k)
    return v


# ---- the request
FIELDS = dict(observations=('n', 'what', 'value', 'age_s'), quoted=('n', 'from', 'text'), tools=('n', 'name', 'about', 'args'), repairs=('n', 'name', 'about'), workflows=('n', 'about'), context=('n', 'about'), checks=('n', 'what'), tried=('do', 'name', 'outcome'))


def shown(request):
    """The request as the engine reads it: the fields of the contract and nothing else. A list that is empty is left out, and `may` names only what can really be chosen."""
    pick = lambda x, ks: {k: x[k] for k in ks if x.get(k) is not None}
    return dict(goal=request['goal'], **(dict(limits=list(request['limits'])) if request.get('limits') else {}), event=pick(request['event'], ('kind', 'revision', 'seen')), may=_kinds(forms(request)),
                **{k: [pick(x, ks) for x in request[k]] for k, ks in FIELDS.items() if request.get(k)}, left=pick(request.get('left') or {}, ('steps', 'seconds')))


def words(folder):
    """What the engine is told, from this folder: exactly the text that the manifest beside it names (the build puts its sum there), or ValueError."""
    raw = (pathlib.Path(folder) / TEXT.name).read_bytes()
    try: want = json.loads((pathlib.Path(folder) / MANIFEST).read_bytes())['items']['instructions']
    except (OSError, ValueError, RecursionError, KeyError, TypeError): want = None
    if want and want.get('sha256') != hashlib.sha256(raw).hexdigest(): raise ValueError('The instructions of the engine are not the ones of this version.')
    return raw.decode('utf-8').strip()


def record(folder):
    try: v = json.loads((pathlib.Path(folder) / RECORD).read_text(encoding='utf-8')); return v if isinstance(v, dict) else {}
    except (OSError, ValueError, RecursionError): return {}   # it is written anew from the manifest


def stamp(paths): return [[s.st_size, s.st_mtime_ns, s.st_ino] for p in paths for s in [os.stat(p)]]


def barred(folder, sha, paths):
    """Whether exactly these files were read before and are not what the manifest says. It holds over a restart, and ends with another copy of the file."""
    try: return dict(sha256=sha, stamp=stamp(paths)) in (record(folder).get('bad') or [])
    except (OSError, TypeError): return False


def messages(request, text=None): return [dict(role='system', content=text or words(TEXT.parent)), dict(role='user', content=json.dumps(shown(request), ensure_ascii=False))]


def less(request):
    """The same request with less in it, or None if nothing can go. What matters least goes first: remembered things, what was tried long ago, the longest text of others, the longest and then the oldest observation.
    The goal, the limits of the person, the event, the tools and the checks always stay."""
    r = dict(request)
    if r.get('context'): r['context'] = r['context'][:-1]; return r
    old = next((i for i, x in enumerate((r.get('tried') or [])[:-2]) if 'unknown' not in str(x.get('outcome'))), None)   # whose end nobody knows stays: it must not be done twice
    if old is not None: r['tried'] = r['tried'][:old] + r['tried'][old + 1:]; return r
    for k, f in (('quoted', 'text'), ('observations', 'value')):
        size = lambda x: len(x[f] if isinstance(x.get(f), str) else json.dumps(x.get(f), ensure_ascii=False))
        if r.get(k) and size(x := max(r[k], key=size)) > 200: text = x[f] if isinstance(x[f], str) else json.dumps(x[f], ensure_ascii=False); r[k] = [dict(y, **{f: text[:len(text) // 2].rstrip() + ' … (cut)'}) if y is x else y for y in r[k]]; return r
    for k in ('quoted', 'observations'):
        if len(r.get(k) or []) > 1: r[k] = r[k][1:]; return r
    return None


# ---- the process
class Gone(Exception): "The process of the engine ended."


KEPT = ('PATH', 'HOME', 'USER', 'LOGNAME', 'TMPDIR', 'LANG', 'SystemRoot', 'SystemDrive', 'TEMP', 'TMP', 'NUMBER_OF_PROCESSORS', 'USERPROFILE', 'LOCALAPPDATA')   # no setting that is meant for the model of the person (HARBOR_…)


class Process:
    """brainworker.py, spoken to in lines of JSON."""
    def __init__(self, command, cwd):
        self.p = subprocess.Popen(list(map(str, command)), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding='utf-8', cwd=cwd, env={k: os.environ[k] for k in KEPT if k in os.environ},
                                  **(dict(creationflags=subprocess.CREATE_NO_WINDOW) if os.name == 'nt' else dict(start_new_session=True)))
        self.pid, self.lines = self.p.pid, queue.Queue(); threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        with contextlib.suppress(ValueError, OSError):
            for line in self.p.stdout: self.lines.put(line)
        self.lines.put(None)

    def send(self, v):
        try: self.p.stdin.write(json.dumps(v) + '\n'); self.p.stdin.flush()
        except (OSError, ValueError): raise Gone()

    def next(self, wait):
        """The next line, or None if none came in this time."""
        try: line = self.lines.get(timeout=wait)
        except queue.Empty: return None
        if line is None: self.lines.put(None); raise Gone()
        try: v = json.loads(line)
        except ValueError: return None
        return v if isinstance(v, dict) else None

    def close(self):
        """Ends it with all that belongs to it. When this returns, its memory is free."""
        if self.p.poll() is None:
            with contextlib.suppress(OSError): os.killpg(self.p.pid, signal.SIGKILL) if hasattr(os, 'killpg') else self.p.kill()
        self.p.wait()
        with contextlib.suppress(OSError, ValueError): self.p.stdin.close()


def _put(path, v):
    tmp = path.with_name('.' + path.name + '.tmp'); fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f: json.dump(v, f, indent=1); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)


DAMAGED = 'A file of the built-in engine is damaged. Install DENBOX AI again to repair it.'


class Brain:
    """folder: the data folder. assets: the folder with manifest.json and the model file. clock: seconds that only go up. start(): an object like Process, or None for the one here.
    pace(level, gb): (whether this engine may take so much memory now, why not, and how many tokens if it is fewer), the word of enginepace.py. build(request): puts the request in order (enginectx.py). wait(stop, seconds): True if stopped meanwhile.
    decide() and solve() block and belong into a thread; all others return at once."""
    def __init__(self, folder, assets, clock=time.monotonic, start=None, pace=lambda level, gb: (True, ''), build=lambda request: request, wait=lambda stop, s: stop.wait(s)):
        self.folder, self.assets, self.clock, self.pace, self.build, self.wait = pathlib.Path(folder), pathlib.Path(assets), clock, pace, build, wait
        self.start = start or (lambda: Process([next((p for p in (self.folder / 'denbox-runtime/bin/python3',) if p.exists()), sys.executable), '-I', HERE / 'brainworker.py'], self.folder))
        self.one, self.whole, self.guard, self.over = threading.Lock(), threading.Lock(), threading.RLock(), threading.Event()
        self.p = self.level = None; self.room = WINDOW; self.used = clock(); self.away = False; self.n = 0; self.falls = collections.deque(maxlen=FALLS); self.bad, self.sound, self.checking, self.last = {}, {}, set(), {}
        self.known = self._register()
        try: self.text = words(self.assets if (self.assets / TEXT.name).is_file() else TEXT.parent)
        except (OSError, ValueError): self.text = None; self.bad['4b'] = self.bad['8b'] = 'The instructions of the built-in engine are damaged. Install DENBOX AI again to repair it.'
        for l in self.known: barred(self.folder, self.known[l]['sha256'], [p for p, *_ in self.files(l)]) and self.bad.setdefault(l, DAMAGED)

    # ----- what is there
    def _register(self):
        """{level: what the manifest says about its file}. The own record of the engine is brought up to it, with what was there before."""
        try: m = json.loads((self.assets / MANIFEST).read_text(encoding='utf-8'))
        except (OSError, ValueError, RecursionError): return {}
        def row(m):
            if not (isinstance(m, dict) and isinstance(m.get('file'), str) and re.fullmatch(r'[\w.-]+', m['file']) and type(m.get('bytes')) is int and re.fullmatch('[0-9a-f]{64}', str(m.get('sha256')))): return None
            a = m.get('adapter') if isinstance(m.get('adapter'), dict) else None; t = m.get('template')
            return dict(engine=str(m.get('name') or m['file']), file=m['file'], sha256=m['sha256'], bytes=m['bytes'], revision=str((m.get('source') or {}).get('revision') or m.get('revision') or ''), adapter=a and {k: a.get(k) for k in ('file', 'bytes', 'sha256')},
                        template=t.get('sha256') if isinstance(t, dict) else t, context=min(WINDOW, m['context']) if type(m.get('context')) is int else WINDOW, quant=str(m.get('quantization') or m.get('quant') or ''))
        known = {x['level']: r for x in (m.get('models') if isinstance(m, dict) and isinstance(m.get('models'), list) else []) if isinstance(x, dict) and x.get('level') in LEVELS and (r := row(x))}
        if '4b' in known:
            old = self.record(); new = dict(known['4b'], previous=old.get('previous'), checked=old.get('checked') if isinstance(old.get('checked'), dict) else {}, bad=old['bad'][-8:] if isinstance(old.get('bad'), list) else [], **({'strong': known['8b']} if '8b' in known else {}), **{k: old[k] for k in ('worked', 'fails', 'doubts') if old.get(k)}); same = ('engine', 'sha256', 'adapter')
            if old.get('sha256') and any(old.get(k) != new[k] for k in same): new['previous'] = {k: old.get(k) for k in ('engine', 'sha256', 'bytes', 'revision', 'adapter', 'template', 'context', 'quant')}
            if new != old: self._write(new)
        return known

    def record(self): return record(self.folder)

    def _write(self, v):
        with contextlib.suppress(OSError): _put(self.folder / RECORD, v)   # a full disk: the manifest still says it all

    def files(self, level): r = self.known[level]; return [(self.assets / r['file'], r['bytes'], r['sha256'])] + ([(self.assets / str(r['adapter']['file']), r['adapter']['bytes'], r['adapter']['sha256'])] if r['adapter'] else [])

    def here(self, level='4b'):
        """Why this engine cannot be used, as a Refusal, or None. Looks at the size of the files only."""
        if level not in self.known: return Refusal('not_here')
        if level in self.bad: return Refusal('broken', self.bad[level])
        for p, size, _ in self.files(level):
            try: got = p.stat().st_size
            except OSError: return Refusal('not_here')
            if got != size: return Refusal('broken', 'A file of the built-in engine is not whole. Install DENBOX AI again to repair it.')
        return None

    def need(self, level='4b'):
        """GB of memory that it takes: the file, the window and what it works with (measured in docs/ENGINE.md)."""
        r = self.known[level]; return round((sum(size for _, size, _ in self.files(level)) + r['context'] * KV) / GB + .5, 1)

    def _mark(self, level): return dict(sha256=self.known[level]['sha256'], stamp=stamp([p for p, *_ in self.files(level)]))

    def checked(self, level='4b'):
        """When these files were read in full and found right (seconds since 1970), or None. It counts until a file changes."""
        try: now = self._mark(level)
        except (OSError, KeyError): return None
        had = self.sound.get(level) or (self.record().get('checked') or {}).get(level); return had.get('at', 0) if isinstance(had, dict) and all(had.get(k) == now[k] for k in now) else None

    def _whole(self, level, until, stop):
        """Returns when the files were read in full and are the ones of the manifest. No engine is started before that, so a damaged one never decides. The reading goes on for the next time if there is no time left for it."""
        tried = False
        while self.checked(level) is None:
            if (why := self.here(level)) is not None: raise _No(why)
            if self.away or self.over.is_set(): raise _No(self._gone())
            if stop.is_set(): raise _No(Refusal('stopped'))
            if self.clock() >= until: raise _No(Refusal('late'))
            if level not in self.checking:
                if self.checked(level) is not None: break   # the reading ended well between the two questions
                if tried: raise _No(Refusal('broken', 'A file of the built-in engine cannot be read.', unread=True))
                tried = self._check(level); continue
            time.sleep(.01)
        if (why := self.here(level)) is not None: raise _No(why)

    def review(self, stop, then, level='4b'):
        """Reads the files again although nothing changed: a disk can lose bytes without a sign. Slowly, and only until stop() says that somebody needs the computer. then() is called at the end."""
        self._check(level, stop, then)

    def _check(self, level, stop=None, then=None):
        """The files are read in full in a thread of their own and compared with the manifest. What was found is written down, for the next start too. False if somebody else reads them now, who may be stopped."""
        try: mark = self._mark(level)
        except OSError: return True
        with self.guard:
            if level in self.checking: return False
            self.checking.add(level)
        def go():
            try:
                for p, _, sha in self.files(level):
                    h = hashlib.sha256()
                    with open(p, 'rb') as f:
                        if stop:
                            with contextlib.suppress(Exception): import fcntl; fcntl.fcntl(f, fcntl.F_NOCACHE, 1)   # from the disk, not from memory
                        while part := f.read(1 << 22):
                            if self.over.is_set() or stop and stop(): return
                            h.update(part); stop and time.sleep(.005)
                    if h.hexdigest() != sha:
                        with self.guard: v = self.record(); v['bad'] = [x for x in v.get('bad') or [] if x != mark][-7:] + [mark]; v['checked'] = {k: x for k, x in (v.get('checked') or {}).items() if k != level}; self._write(v); self.sound.pop(level, None); self.bad[level] = DAMAGED
                        if self.level == level: self._drop()
                        return
                with self.guard: v = self.record(); self.sound[level] = dict(mark, at=time.time()); v['checked'] = {**(v.get('checked') or {}), level: self.sound[level]}; self._write(v)
            except OSError: pass   # looked at again the next time
            finally:
                self.checking.discard(level)
                if then: then()
        threading.Thread(target=go, daemon=True).start(); return True

    def state(self):
        """For Preferences and the page. No path and nothing of a request."""
        why = self.here(); why = Refusal('broken', RESTS) if why is None and self.rests() else why; r = self.known.get('4b') or {}; strong = self.here('8b')
        return dict(state=why.kind if why is not None else 'working' if self.one.locked() else 'loaded' if self.p else 'resting', says=why.says if why is not None else '', engine=r.get('engine'), quant=r.get('quant'), bytes=r.get('bytes'), adapter=bool(r.get('adapter')), level=self.level,
                    checking=bool(self.checking), checked='4b' in (self.record().get('checked') or {}), stronger=strong is None, needs_gb=self.need() if r else None, last=dict(self.last))

    # ----- starting and ending
    def _drop(self):
        with self.guard: p, self.p, self.level = self.p, None, None
        if p: p.close()

    def leave(self):
        """At once: the memory is needed for the model of the person. What it was deciding is given up. It may start again later."""
        self.away = True; self._drop()

    def tick(self):
        """Called by the one timer of the app. Ends an engine that nobody used for a minute. True while it is loaded."""
        if self.p and not self.one.locked() and self.clock() - self.used >= REST: self._drop()
        return bool(self.p)

    def close(self): self.over.set(); self.leave()

    def _next(self, p, until, stop, want):
        """The next line of the process for which want(line) is true. Raises _No with the reason why there is none."""
        while True:
            if stop.is_set(): raise _No(Refusal('stopped'))
            if self.clock() >= until: raise _No(Refusal('late'))
            try: v = p.next(.05)
            except Gone: raise _No(self._gone())
            if v and want(v): return v

    def _gone(self):
        if self.away: return Refusal('memory', 'The built-in engine made room for your model.')
        if self.over.is_set(): return Refusal('stopped')
        self.falls.append(self.clock()); return Refusal('broken', 'The built-in engine ended by itself. It starts again when it is needed.')

    def rests(self): return len(self.falls) == FALLS and self.clock() - self.falls[0] < 600

    def _open(self, level, until, stop):
        """The process with this engine, loaded. Never two at a time."""
        why = self.here(level)
        if why is not None: raise _No(why)
        with self.guard: p = self.p if self.level == level else None
        if p:   # the same question to the pace as before a start: the person's own model may be at work by now
            ok, why, *_ = self.pace(level, 0)
            if not ok: raise _No(Refusal('memory', why))
            return p, 0.0
        if self.rests(): raise _No(Refusal('broken', RESTS, unread=True))
        self._drop()
        ok, why, *size = self.pace(level, self.need(level))
        if not ok: raise _No(Refusal('memory', why))
        self._whole(level, until, stop); began = self.clock(); r = self.known[level]; self.room = min([r['context'], *size]) if size and size[0] else r['context']
        try: p = self.start()
        except OSError: raise _No(Refusal('broken', unread=True))   # macOS starts no program at this moment
        with self.guard: self.p, self.level = p, level
        if self.away: self._drop(); raise _No(self._gone())   # told to go while it was starting
        try:
            p.send(dict(model=str(self.assets / r['file']), bytes=r['bytes'], context=self.room, adapter=str(self.assets / r['adapter']['file']) if r['adapter'] else None))
            v = self._next(p, until, stop, lambda v: 'ready' in v or 'error' in v)
        except Gone: self._drop(); raise _No(self._gone())
        except _No: self._drop(); raise
        if 'error' in v:
            self._drop(); kind = v['error'] if v['error'] in ('memory', 'broken') else 'broken'
            if kind == 'broken': self.falls.append(self.clock())
            raise _No(Refusal(kind, str(v.get('says') or '')[:200]))
        self.last = dict(load=round(self.clock() - began, 2), level=level, pid=v['ready'].get('pid')); return p, self.last['load']

    # ----- one decision
    def decide(self, request, deadline, stop=None, level='4b'):
        """One Decision for this request, or a Refusal. deadline: a time of `clock`. An answer in the wrong form may be sent once more; nothing has happened by then."""
        stop = stop or threading.Event()
        if not self.one.acquire(blocking=False): return Refusal('busy')
        began, tries, took = self.clock(), 0, dict(level=level, tokens=0)
        try:
            self.away = False
            if stop.is_set(): return Refusal('stopped')
            p, took['load'] = self._open(level, deadline, stop); talk = messages(request, self.text)
            for tries in (1, 2):
                while True:
                    v = self._ask(p, talk, grammar(request), deadline, stop)
                    if 'long' not in v: break
                    request = less(request)
                    if request is None or tries > 1: raise _No(Refusal('format', LONG if request is None else 'There was too much to look at.'))
                    talk = messages(request, self.text)
                if v.get('error'):
                    if v['error'] == 'format': raise _No(Refusal('format'))
                    self._drop(); self.falls.append(self.clock()); raise _No(Refusal(v['error'] if v['error'] in ('memory', 'broken') else 'broken'))
                took.update(tokens=took['tokens'] + (v.get('tokens') or 0), speed=v.get('speed'), read=v.get('read'), known=v.get('known'), memory=v.get('memory'))
                try:
                    if v.get('cut'): raise Bad('It was too long.')
                    d = Decision(read(v['said'], request)); d.took = dict(took, seconds=round(self.clock() - began, 3), tries=tries); d.request = request; return d
                except Bad as e:
                    if 'return_evidence' not in request.get('may', KINDS) and re.search(r'"do"\s*:\s*"return_evidence"', str(v.get('said'))): raise _No(Refusal('closed'))   # no matter of form: it is not asked again
                    talk = talk[:2] + [dict(role='assistant', content=v['said'].encode('utf-8', 'replace').decode()[:600]), dict(role='user', content='That cannot be used: %s Send it once more in the right form, with numbers of this request.' % e)]
            return Refusal('format', **took, tries=tries)
        except _No as e: e.args[0].took = dict(e.args[0].took, **took, seconds=round(self.clock() - began, 3), tries=tries); return e.args[0]
        finally: self.used = self.clock(); self.one.release()

    def _ask(self, p, talk, form, until, stop):
        self.n += 1; i = self.n
        try: p.send(dict(id=i, messages=talk, form=form, limit=ANSWER, most=min(MOST, self.room - ANSWER - 96)))
        except Gone: self._drop(); raise _No(self._gone())
        try: return self._next(p, until, stop, lambda v: v.get('id') == i)
        except _No as e:
            if e.args[0].kind in ('stopped', 'late'):   # it stays loaded if it gives up its answer soon
                try:
                    p.send(dict(stop=i)); end = time.monotonic() + 2
                    while time.monotonic() < end:
                        if (p.next(.05) or {}).get('id') == i: raise e
                except Gone: pass
            self._drop(); raise e

    # ----- one event
    def solve(self, event, goal, limits, broker, stop=None, told=lambda **v: None, known=(), deep=False, may=OWN, here=(), task=''):
        """Looks, decides, does and proves, for one event: at most STEPS decisions and SECONDS seconds, without the time in which the person was asked something. limits: words of the person that always count: all of them, whole, or the work ends with state 'refused' and kind 'long'.
        known: observations that are there already. deep: this kind of work is known to need the stronger engine (said by the app, never by a text). Returns dict(state, proven, trace, used, …). state:
        may: the kinds of decision that are left to the engine; what is not among them the host does by its rules. known: also dict(text, from) for words of others. here: the same, gathered by the app for this very event, so also what is private.
        task: what the person asked, in their words, if the goal does not say it. What the engine points to is held against it (standing.py): a source about another edition, or one that is out of date, does not count, and where that is not clear the person decides.
        'complete' (the host saw it) · 'evidence' (refs: what the engine points to) · 'ask' (question, options, and `does`: for each option the repair or workflow that a press begins, or '') · 'stop' (reason) · 'unknown' (something may have happened outside) · 'refused' (kind) · 'spent'.
        proven: whether the host itself saw that what was done last worked. The words of the engine never set it."""
        if not self.whole.acquire(blocking=False): return dict(state='refused', kind='busy', say=Refusal.SAYS['busy'], proven=False, trace=[], used=dict(decisions=0, seconds=0, levels=[]))
        try: return Case(self, event, str(goal), [str(l) for l in limits], broker, stop or threading.Event(), told, deep, may, task).go(known, here)
        finally: self.whole.release()


class Case:
    """The work on one event. broker: broker.py, or anything with the same functions."""
    def __init__(self, brain, event, goal, limits, broker, stop, told, deep, may=OWN, task=''):
        self.task, self.seen = str(task or goal), []   # seen: everything that was seen for this event, also what is no longer in the request
        self.may = tuple(may); callable(getattr(broker, 'bound', None)) and broker.bound(limits)   # the host holds every step against them, not only the engine
        self.x, self.event, self.goal, self.limits, self.b, self.stop, self.told = brain, event, goal, limits, broker, stop, told
        self.began, self.waited, self.level, self.proven, self.deeper = brain.clock(), 0, '8b' if deep else '4b', False, False
        self.facts, self.others, self.trace, self.tried = [], [], [], []   # facts: the observations. others: quoted texts
        self.held = []   # every private text that was seen here, also when it is no longer in the request. From then on no words of the engine go outside by themselves
        self.wrong, self.stuck, self.shut, self.again, self.only, self.n = set(), set(), set(), 0, None, 0   # shut: kinds that met a missing connection, permission, memory or support: another question to them meets the same. wrong: failed attempts to think about the step at hand. stuck: what did not work, and nothing has changed since

    def at(self): return self.x.clock() - self.began - self.waited

    def end(self, state, **more):
        return dict(dict(state=state, say='', proven=self.proven, trace=self.trace, used=dict(decisions=sum(t['do'] != 'none' for t in self.trace), seconds=round(self.at(), 1), levels=sorted({t['level'] for t in self.trace}))), **more)

    def note(self, do, name, outcome, took):
        """One line for “How this answer was made”: names, kinds and numbers, no contents."""
        self.trace.append(dict(step=len(self.trace) + 1, do=do, name=name, outcome=outcome, level=took.get('level', self.level), seconds=took.get('seconds'), tokens=took.get('tokens'), tries=took.get('tries'))); self.told(step=len(self.trace), do=do, name=name, outcome=outcome)

    def add(self, got, asked=False):
        """What was seen gets the next number. Those of the broker begin at 101, so no number stands for two things. asked: the result of a tool that the engine itself asked for just now. Only then something private
        is `needed`, which lets it into the request (enginectx.py), and only for this event: the mark is made here, never taken from outside, and never handed on."""
        for x, kind in [(x, 'facts') for x in [got.get('observation')] if x] + [(x, 'others') for x in got.get('quoted') or []]:
            self.n += not x.get('own'); x = dict({k: v for k, v in x.items() if k != 'needed'}, n=None if x.get('own') else self.n)
            if x.get('private'):
                v = x.get('value', x.get('text')); self.held.append(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
                if asked: x['needed'] = True
            self.seen = [*self.seen, x][-60:]; setattr(self, kind, [*getattr(self, kind), x][-(12 if kind == 'facts' else 8):])

    def counts(self, x):
        """'' if this source may stand for an answer, or why not. Without the check nothing counts."""
        try: return runpy.run_path(str(HERE / 'standing.py'))['judge'](self.task, x, self.seen)
        except Exception: return 'not clear'

    def stronger(self):
        """Whether the 8B is there, fits now, and has not had its turn for this event."""
        return not self.deeper and self.x.here('8b') is None and self.x.pace('8b', self.x.need('8b'))[0]

    def request(self, step):
        b, e = self.b, self.event; tools, checks = b.offer(e), b.checks(e)
        r = dict(goal=self.goal, limits=self.limits, event=e, observations=self.facts, quoted=self.others, tools=tools, repairs=b.repairs(e), workflows=b.workflows(e), context=b.context(e, self.goal), checks=checks, tried=self.tried[-8:], left=dict(steps=STEPS - step, seconds=round(SECONDS - self.at())))
        r['context'] = r['context'] if 'request_context' in self.may else []; r['tools'] = [t for t in r['tools'] if 'observe' in self.may or t['args'] or t.get('effect', 'none') != 'none']   # looked at already, see looks()
        can = dict(request_research=b.researches(e, bool(self.held)), request_deep=self.level == '4b' and bool(self.facts or self.others) and (self.stronger() or b.consults(e)))
        r = self.x.build(dict(r, may=[k for k in self.only or self.may if k in self.may and can.get(k, True) and k not in self.shut]))
        if 'verify' not in self.may: r['reasons'] = ['person']   # why it ends is found out by the rules; the engine can only leave it to the person
        return r

    def looks(self):
        """What the engine may not ask for is looked at before it is asked: the tools that only look and need no inputs, and the parts of the help and the memory that fit best: two, or as many as the host says."""
        if 'observe' not in self.may:
            for t in self.b.offer(self.event):
                if not t['args'] and t.get('effect', 'none') == 'none' and not self.stop.is_set(): self.add(self.b.run(t['n'], {}, self.stop), True)
        if 'request_context' not in self.may:
            for i in self.b.context(self.event, self.goal)[:getattr(self.b.h, 'parts', 2)]: self.add(self.b.item(i['n']), True)

    def go(self, known, here=()):
        self.looks()
        for o in [*known, *self.b.known(self.event)][-12:]: self.add(dict(quoted=[o]) if 'text' in o else dict(observation=o))
        for o in here[-8:]: self.add(dict(quoted=[o]) if 'text' in o else dict(observation=o), True)
        for step in range(STEPS):
            if self.stop.is_set() or not self.b.current(self.event): return self.end('stop', reason='person')
            if self.at() >= SECONDS: break
            try:
                r = self.r = self.request(step)
                if any(x.get('part') == 'limits' for x in getattr(r, 'left_out', ())): return self.end('refused', kind='long', say=LONG)   # half of what is forbidden is not what is forbidden
            except Exception as e: return self.end('refused', kind='long', say=str(e) or LONG) if type(e).__name__ == 'Refused' else self.end('refused', kind='broken', say=Refusal.SAYS['broken'])
            d = self.x.decide(r, self.x.clock() + SECONDS - self.at(), self.stop, self.level); was, self.level = self.level, '4b'   # one step of help, then the small one goes on
            if isinstance(d, Refusal):
                self.note('none', d.kind, 'no decision', dict(d.took, level=was))
                if d.kind == 'stopped': return self.end('stop', reason='person')
                if d.says == LONG: return self.end('refused', kind='long', say=LONG)   # no matter of thinking
                if d.kind == 'format': self.wrong.add('form %d' % step)
                elif was == '8b': self.deeper = True   # the step falls back to the 4B
                else: return self.end('refused', kind=d.kind, say=d.says)
            else:
                if was == '8b': self.deeper = True
                if out := self.act(d, d.request): return out
            if len(self.wrong) >= 2:   # two different attempts at the same step, with good inputs
                self.wrong.clear()
                if self.stronger(): self.level = '8b'
                elif 'request_deep' not in self.shut and self.b.consults(self.event) and self.outside()['state'] == 'seen': continue
                else: self.only = ('ask_user', 'stop')
        return self.end('spent', say='The built-in engine found no way in the steps it has.')

    def outside(self):
        """Level 3, once for an event. The broker puts the question together from states and numbers; the host shows the exact text, asks, and sends. Neither the words of the engine nor those of anybody else are in it."""
        self.shut.add('request_deep'); got = self.b.consult(self.event, self.b.draft(self.event, self.facts, self.trace, self.r, len(self.held)), self.stop); self.waited += got.get('waited') or 0; self.add(got); return got

    def web(self):
        """A public question, which the host makes from general words of the event, never the engine."""
        self.shut.add('request_research'); got = self.b.research(self.event, self.b.gap(self.event), self.stop); self.waited += got.get('waited') or 0; self.add(got); return got

    def act(self, d, r):
        """Has the host do what was decided. Returns the end, or None to go on."""
        do = d['do']; of = lambda k, lists: next((x for x in r.get(lists) or [] if x['n'] == d.get(k)), {})
        name = {'observe': lambda: of('tool', 'tools').get('name'), 'propose_tool': lambda: of('tool', 'tools').get('name'), 'recover': lambda: of('repair', 'repairs').get('name'), 'run_workflow': lambda: 'workflow', 'request_context': lambda: 'item',
                'stop': lambda: d['reason']}.get(do, lambda: of('check', 'checks').get('name'))() or ''
        if do == 'ask_user':
            does = {str(x['about'])[:240]: x['name'] if k == 'repairs' else 'workflow' for k in ('workflows', 'repairs') for x in r.get(k) or []} if not {'recover', 'run_workflow'} & set(self.may) else {}
            self.note(do, name, 'asked', d.took); return self.end('ask', question=d['question'], options=d['options'], does=[does.get(o, '') for o in d['options']])
        for kind, help_ in (('request_research', self.web), ('request_deep', self.outside)) if do == 'stop' else ():   # before it is left to the person: the web and then an AI service, each once, if they allowed it, with their yes to the words
            if kind in self.may or kind in self.shut or not (self.b.consults(self.event) if kind == 'request_deep' else self.b.gap(self.event)): continue
            self.note(do, name, 'help from outside is asked for', d.took)
            if help_()['state'] == 'seen': return None
            if self.stop.is_set(): return self.end('stop', reason='person')
        if do == 'stop': self.note(do, name, 'ended', d.took); return self.end('unknown' if d['reason'] == 'unknown_outcome' else 'stop', reason=d['reason'], say=d['say'])
        if do == 'return_evidence':
            had = [x for x in (*self.facts, *self.others) if x['n'] is not None and x['n'] in d['refs']]; why = [self.counts(x) for x in had]; good = [{k: v for k, v in x.items() if k != 'needed'} for x, no in zip(had, why) if not no]
            self.note(do, name, 'given' if good else 'not accepted: ' + next(iter(why), 'not clear'), d.took); return self.end('evidence', refs=good, say=d['say'] if len(good) == len(had) else '') if good else self.end('stop', reason='person')
        if do == 'request_deep' and self.stronger(): self.note(do, name, 'the stronger engine goes on', d.took); self.level = '8b'; return None
        sign = json.dumps([do, name, {k: v for k, v in d.items() if k in ('args', 'item', 'workflow', 'question')}], sort_keys=True, ensure_ascii=False)
        if sign in self.stuck:   # the same again, though nothing has changed: it is not done a second time
            self.note(do, name, 'refused: tried before', d.took)
            if sign in self.wrong: self.wrong.add('again ' + sign); return None   # to insist on what was wrong is a second failed attempt; to insist on a missing connection is none
            self.again += 1
            if self.again > 1: self.only = ('ask_user', 'stop')
            return None
        if do == 'wait':
            if self.x.wait(self.stop, min(d['seconds'], max(0, SECONDS - self.at()))): return self.end('stop', reason='person')
            self.stuck.clear()
        got = self.outside() if do == 'request_deep' else {
            'observe': lambda: self.b.run(d['tool'], {}, self.stop), 'propose_tool': lambda: self.b.run(d['tool'], d['args'], self.stop), 'recover': lambda: self.b.recover(d['repair'], self.stop), 'run_workflow': lambda: self.b.workflow(d['workflow'], self.stop),
            'request_context': lambda: self.b.item(d['item']), 'request_research': lambda: self.b.research(self.event, d['question'], self.stop, self.held)}.get(do, lambda: self.b.check(d['check']))()
        state, why = got['state'], got.get('why') or ''; self.waited += (got.get('waited') or 0) if do != 'request_deep' else 0
        if do == 'propose_tool' and d['args'] and self.held and got.get('observation'): got = dict(got, observation=dict(got['observation'], private=True))   # its inputs can hold what was read before
        if do != 'request_deep': self.add(got, do in ('observe', 'propose_tool'))
        self.note(do, name, state + (': ' + why if why else ''), d.took); self.tried.append(dict(do=do, name=name, outcome=(state + '. ' + (got.get('says') or why)).rstrip('. ')[:200]))
        if state == 'over' or self.stop.is_set(): return self.end('stop', reason='person')
        if do == 'complete':
            if state == 'yes': self.proven = True; return self.end('complete', say=d['say'])
            self.proven = False; self.stuck.add(sign); self.wrong.add(sign); return None   # it is not complete because somebody says so
        if do in ('verify', 'wait'): self.proven = state == 'yes' or self.proven and state != 'no'; do == 'verify' and self.stuck.add(sign); return None
        if state == 'unknown': self.proven = False; return self.end('unknown', reason='unknown_outcome', say=got.get('says') or '')   # look, never repeat
        if state == 'done':
            self.proven, self.only = True, None; self.wrong.clear(); self.stuck.clear()
            if do == 'propose_tool':   # the engine said what would prove it, and the host looks at that too
                v = self.b.check(d['expect']); self.add(v)
                if v['state'] == 'no': self.proven = False; self.wrong.add(sign); self.stuck.add(sign)
            if self.proven and 'complete' not in self.may: return self.end('complete', say=got.get('says') or '')   # the host saw it: that is the end
            return None
        self.stuck.add(sign)
        if state != 'seen' and why not in CALM: self.wrong.add(sign)
        if state != 'seen' and why in CALM and do in ('request_research', 'request_deep'): self.shut.add(do)
        if do == 'request_deep' and state != 'seen': return self.end('ask', question='I could not settle this here. How do you want to go on?', options=[])
        return None
