"""What happens in DENBOX, and which rule looks after it (docs/ENGINE_EVENTS.md). Shared by all systems; no model, no network, no clock of its own, and nothing of macOS or Windows.

The app says what it saw: desk.say('answer.saved', 'turn:812', turn=812, room=3, open=True). triggers.json holds the rules. A rule that fits is started by tick(), which the app calls
about once a second and only while pending() is not None. What is then done is the business of mend.py. This file decides only whether, when and how often, and it keeps what must outlive the app.

An event carries numbers, yes and no, and words from a closed list. Text, names of files, addresses and keys cannot get in: a value that does not fit its field is left out and counted.
What a rule must not do is written as an exclusion, and an exclusion that nobody can answer counts as true: not known means hands off. An effect that has perhaps happened outside
is written down before it starts, and nothing touches its origin again until somebody has looked, also after the app was opened again.

say() never raises and never waits for the disk. It may be called from any thread. act and told are called only out of tick() and chosen(), in their thread, never while the lock is held."""
import collections, contextlib, copy, hashlib, itertools, json, math, os, pathlib, re, threading

HERE = pathlib.Path(__file__).resolve().parent
FILE, ASIDE, VERSION = 'system-events.json', 'system-events.damaged.json', 1
HOPS, SLOTS = 3, 4                     # how far an event may be from the first one of its line, and jobs at the same time
DOUBLE, GATHER = 60, 60                # seconds in which the same event is one, and in which a rule speaks once
RATE, HOURLY = 5, 60                   # starts of one rule in a minute, of all rules in an hour
WAITING, KNOWN, OPEN = 1000, 2000, 200 # as many wait, are remembered, and may be open outside
LIFE, DAY = 600, 86400
LOOKS = ('outcome.open', 'action.unknown')   # a step of which nobody knows whether it was done: looked at also after Stop
ORIGIN = re.compile(r'[a-z][a-z_]{0,23}(?::(?:\d{1,15}(?:-\d{1,9})?|[0-9a-f]{12}|[a-z_]{1,20}))?')
KIND, NAME = re.compile(r'[a-z]+(?:\.[a-z_]+)+'), re.compile(r'[a-z][a-z_]*')
OPS = ('is', 'not', 'in', 'over', 'under', 'at_least', 'at_most')
OUTCOMES = ('mended', 'not_needed', 'told', 'asked', 'later', 'failed', 'not_offered', 'unknown', 'stopped')
GROUPS = dict(A='Answers', B='Harder steps', C='Tasks and tools', D='What you correct', E='The internet', F='The whole app')
EFFECTS = ('none', 'local', 'outside')
NEED = ('id', 'group', 'title', 'on', 'when', 'never_when', 'reads', 'may', 'proof', 'most', 'wait', 'then', 'shown', 'wants_model', 'effect')
MORE = dict(settle=0, unless=(), many=None, life=LIFE, seconds=60, anew=DAY, yields=False, asks_model=False, wakes=())


def mark(text):
    """An origin for something that has only a name, such as a model: 'model:' + mark(key). The name cannot be read back from it."""
    return hashlib.sha256(str(text).encode('utf-8', 'replace')).hexdigest()[:12]


# ------------------------------------------------------------------ what can be seen in a text. It is only looked at; what comes out are numbers and words
def loops(text):
    """How many characters are worth keeping if the end of an answer says the same thing over and over, otherwise None. The same words at least four times without anything between them, 240 characters or more.
    Not in code and not in a table, where equal lines are usual. Cheap enough for once a second: only the last 4,000 characters are looked at."""
    if text.count('```') % 2: return None
    end = re.sub(r'(?m)^(\s*)\d+([.)])', lambda m: m[1] + '#' * (len(m[0]) - len(m[1]) - 1) + m[2], text[-4000:])[::-1]   # “1. … 2. …” with the same words is the same
    far, k, best = [0] * len(end), 0, None
    for n in range(1, len(end)):   # the longest beginning of the reversed text that comes back again and again
        while k and end[n] != end[k]: k = far[k - 1]
        k += end[n] == end[k]; far[n] = k; unit = n + 1 - k
        if n + 1 >= max(240, 4 * unit): best = n + 1, unit
    if not best or '|' in end[:best[1]] or sum(c.isalpha() for c in end[:best[1]]) * 3 < best[1]: return None
    return len(text) - best[0] + best[1]


def wants_repeats(question):
    """Whether the person asked for something in which words come again. In doubt yes: then nobody cuts it."""
    return bool(re.search(r'\b(?:repeat\w*|again and again|over and over|times|twice|copies|lines|rows|song|lyrics|chorus|poem|refrain|mantra|chant|pattern|filler|placeholder|lorem|wiederhol\w*|mal|lied\w*|gedicht\w*|zeilen|r[ée]p[èée]t\w*|fois|chanson|po[èe]me|repet\w*|repit\w*|veces|canci[óo]n|poema)\b|\d+\s*(?:x|×|mal|times)\b', question, re.I))


def oddity(text):
    """'open_code': it ends in the middle of code; 'letters': signs that are no letters; or ''."""
    if sum(c == '\ufffd' or ord(c) < 32 and c not in '\n\r\t' for c in text) >= 3: return 'letters'
    return 'open_code' if len(re.findall(r'(?m)^\s*```', text)) % 2 else ''


# ------------------------------------------------------------------ the small language of conditions
def holds(c, seen):
    """True, False, or None if a fact is missing that decides it. c: ['field', op, value], {'all': […]}, {'any': […]}, {'not': c}, or a list of conditions, of which all must hold."""
    if isinstance(c, dict):
        how, v = next(iter(c.items()))
        if how == 'not': got = holds(v, seen); return None if got is None else not got
        every = [holds(x, seen) for x in v]
        if how == 'any': return True if True in every else None if None in every else False
        return False if False in every else None if None in every else True
    if not c or not isinstance(c[0], str): return holds({'all': c}, seen)
    field, op, want = c
    if field not in seen: return None
    have = seen[field]
    return {'is': lambda: have == want, 'not': lambda: have != want, 'in': lambda: have in want, 'over': lambda: have > want, 'under': lambda: have < want,
            'at_least': lambda: have >= want, 'at_most': lambda: have <= want}[op]()


def asks(c):
    """The fields a condition looks at."""
    if isinstance(c, dict): return asks(next(iter(c.values())))
    return {c[0]} if c and isinstance(c[0], str) else set().union(*map(asks, c))


def _fits(spec, v):
    """The value as it is kept, or None if it does not fit its field."""
    if isinstance(spec, (list, tuple)): return v if isinstance(v, str) and v in spec else None
    if spec == 'bool': return v if isinstance(v, bool) else None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or abs(v) > 2 ** 53: return None
    return round(float(v), 3) if spec == 'float' else v if isinstance(v, int) else None


def _sound(c, fields, where):
    """Raises ValueError for a condition that could never be right."""
    if isinstance(c, dict):
        if len(c) != 1 or next(iter(c)) not in ('all', 'any', 'not'): raise ValueError('%s: a condition has one of all, any, not' % where)
        how, v = next(iter(c.items()))
        if how == 'not': return _sound(v, fields, where)
        if not isinstance(v, list) or not v: raise ValueError('%s: “%s” needs conditions' % (where, how))
        for x in v: _sound(x, fields, where)
        return
    if not isinstance(c, list): raise ValueError('%s: not a condition' % where)
    if not c or not isinstance(c[0], str):
        for x in c: _sound(x, fields, where)
        return
    if len(c) != 3 or c[1] not in OPS: raise ValueError('%s: not a condition: %s' % (where, c))
    field, op, want = c; spec = fields.get(field)
    if spec is None: raise ValueError('%s: the event has no “%s”' % (where, field))
    if op in ('over', 'under', 'at_least', 'at_most') and spec not in ('int', 'float'): raise ValueError('%s: “%s” is no number' % (where, field))
    if op == 'in' and (not isinstance(want, list) or not want): raise ValueError('%s: “in” needs a list' % where)
    for v in want if op == 'in' else [want]:
        if _fits('float' if spec == 'int' else spec, v) is None: raise ValueError('%s: “%s” cannot be %r' % (where, field, v))


def _fields(name, fields):
    """The fields of a kind, looked at."""
    if not KIND.fullmatch(str(name)): raise ValueError('Not a name for an event: %r' % (name,))
    for k, spec in fields.items():
        if not NAME.fullmatch(k) or k in ('kind', 'origin', 'revision', 'room', 'turn', 'parent', 'self'): raise ValueError('%s: “%s” cannot be a field' % (name, k))
        if spec not in ('bool', 'int', 'float') and not (isinstance(spec, (list, tuple)) and spec and all(isinstance(w, str) and re.fullmatch(r'[a-z][a-z_]{0,23}', w) for w in spec)): raise ValueError('%s: “%s” has no type' % (name, k))
    return {k: tuple(s) if isinstance(s, list) else s for k, s in fields.items()}


def check(rule, kinds, words):
    """The rule with everything it left out, or ValueError. words: what triggers.json says in plain words for reads, may and proof."""
    r, who = {**MORE, **copy.deepcopy(rule)}, str(rule.get('id'))
    if miss := [k for k in NEED if k not in rule]: raise ValueError('%s: missing %s' % (who, ', '.join(miss)))
    if odd := set(r) - set(NEED) - set(MORE): raise ValueError('%s: unknown %s' % (who, ', '.join(sorted(odd))))
    if not re.fullmatch(r'[a-z][a-z_]{1,39}', who) or r['group'] not in GROUPS or r['effect'] not in EFFECTS: raise ValueError('%s: id, group or effect' % who)
    for k in [r['on'], *r['unless'], *r['wakes']]:
        if k not in kinds: raise ValueError('%s: nobody says “%s”' % (who, k))
    if not isinstance(r['never_when'], list): raise ValueError('%s: never_when is a list' % who)
    for c in [r['when'], *r['never_when']]: _sound(c, kinds[r['on']], who)
    if not r['may'] or not r['reads']: raise ValueError('%s: reads and may cannot be empty' % who)
    for part, names in (('reads', r['reads']), ('may', r['may']), ('proof', [r['proof']])):
        for n in names:
            if n not in words[part]: raise ValueError('%s: no words for %s “%s”' % (who, part, n))
    for k, low, high in (('most', 1, 50), ('wait', 0, DAY), ('settle', 0, DAY), ('life', 1, 7 * DAY), ('seconds', 1, 3600), ('anew', 1, 90 * DAY)):
        if isinstance(r[k], bool) or not isinstance(r[k], (int, float)) or not low <= r[k] <= high: raise ValueError('%s: %s' % (who, k))
    if r['anew'] <= r['wait'] + r['seconds']: raise ValueError('%s: its tries would be forgotten between two of them' % who)
    if r['many'] is not None and (set(r['many']) != {'count', 'seconds', 'by'} or r['many']['by'] not in ('origin', 'room', 'kind') or not 2 <= r['many']['count'] <= 50 or not 1 <= r['many']['seconds'] <= 90 * DAY): raise ValueError('%s: many' % who)
    if set(r['then']) - {'say', 'offer'} or not isinstance(r['then'].get('say'), str): raise ValueError('%s: then' % who)
    offer = r['then'].setdefault('offer', [])
    if len(offer) == 1 or len(offer) > 4 or any(len(o) != 2 or not o[0] or o[1] and o[1] not in words['may'] for o in offer): raise ValueError('%s: 0 or 2 to 4 choices' % who)
    if 'ask' in r['may'] and not offer: raise ValueError('%s: it asks and offers nothing' % who)
    if r['may'][0] in ('tell', 'ask') and (not (r['shown'] or r['then']['say']) or r['effect'] != ('none' if set(r['may']) <= {'tell', 'ask'} or not r['wants_model'] else 'local')): raise ValueError('%s: it only speaks, so it needs a sentence and no effect' % who)   # what else stands there is for the engine to choose from
    if not isinstance(r['wants_model'], bool) or not isinstance(r['yields'], bool) or not isinstance(r['asks_model'], bool): raise ValueError('%s: yes or no' % who)
    for t in (r['title'], r['shown'], r['then']['say']):
        if len(t) > 240: raise ValueError('%s: too long to read' % who)
        for f in re.findall(r'\{(.*?)\}', t):
            if f not in kinds[r['on']]: raise ValueError('%s: the sentence names “%s”' % (who, f))
    return r


def shipped(path=None):
    """triggers.json as (kinds, words, rules in their order). ValueError or OSError if it is not whole."""
    v = json.loads(pathlib.Path(path or HERE / 'triggers.json').read_text(encoding='utf-8'))
    if v.get('version') != VERSION: raise ValueError('This version cannot read these rules.')
    kinds, rules = {k: _fields(k, f) for k, f in v['kinds'].items()}, {}
    for r in v['rules']:
        if r.get('id') in rules: raise ValueError('%s: twice' % r['id'])
        rules[r['id']] = check(r, kinds, v['words'])
    return kinds, v['words'], rules


class Job:
    """One start of one rule, for mend.py. event and rule are copies. n: how many tries went before. names: the repairs that may be used. person: somebody pressed a button for it, choice: which one, from 0.
    more: what the built-in engine adds to the sentence of the rule: (a sentence with what it points to, buttons [(label, repair)]). A button counts only if the rule names its repair."""
    def __init__(self, desk, number, event, rule, n, names, person, choice=None):
        self.desk, self.number, self.event, self.rule, self.n, self.names, self.person, self.choice = desk, number, event, rule, n, names, person, choice
        self.over, self.began, self.more = threading.Event(), desk.clock(), None

    def alive(self):
        """Whether it still counts: not stopped, not taken over, not deleted, and nothing newer of the same origin. Asked before every step."""
        return not self.over.is_set()

    def sleep(self, seconds):
        """Waits. False as soon as it does not count any more."""
        return not self.over.wait(seconds)

    def done(self, outcome, by=''):
        """How it went, once: one of OUTCOMES. False if it had been ended before, and then nothing counts any more."""
        return self.desk._over(self, outcome, by)

    @contextlib.contextmanager
    def within(self):
        """What the same thread says in here is known to come from this job."""
        was = getattr(self.desk.here, 'event', None); self.desk.here.event = self.event['id']
        try: yield self
        finally: self.desk.here.event = was


class Desk:
    """folder: where system-events.json lies. clock(): seconds since 1970. act(job): starts a repair and returns at once (mend.Mender.act). told(v): what the page shows, on the thread described above:
    dict(rule, group, title, say, state, origin, room, turn, more, ask, options). state: told, mended, asks, failed, unknown. more: as many others of the same rule. ask and options: for chosen()."""
    def __init__(self, folder, clock, act, told, path=None):
        self.folder, self.clock, self.act, self.tell = pathlib.Path(folder), clock, act, told
        self.lock, self.disk, self.here = threading.RLock(), threading.Lock(), threading.local()
        self.waits, self.running, self.questions = collections.OrderedDict(), {}, collections.OrderedDict()   # (rule, origin) → [due, event, until, tried again]; number → Job; number → (event, rule, choices)
        self.last, self.ids, self.revs, self.lines = (collections.OrderedDict() for _ in range(4))   # (kind, origin) → event; id → event; origin → [revision, closed]; origin → the event it comes from
        self.crowds, self.begun, self.spoke, self.held = collections.OrderedDict(), {}, {}, {}   # for many; starts of a rule; when a rule spoke; what it says after that
        self.hour, self.lately, self.out = collections.deque(maxlen=HOURLY), collections.deque(maxlen=50), []
        self.left, self.unsure = collections.Counter(), {}   # events that led to nothing, by reason; and which fact a rule missed
        self.count, self.number = itertools.count(1), itertools.count(1); self.dirty, self.wrote, self.fault = False, 0, ''
        try: self.kinds, self.words, self.all = shipped(path)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:   # the app goes on without any rule, and says so
            self.kinds, self.words, self.all, self.fault = {}, dict(reads={}, may={}, proof={}, said={}), {}, str(e)
            self._say_plain('failed', 'The list of situations that DENBOX AI looks after could not be read, so nothing is repaired by itself. Your chats work as usual.')
        self._index(); self._load()

    # ------------------------------------------------------------ what is kept
    def _load(self):
        fresh = dict(v=VERSION, boot=0, paused=[], removed=[], counts={}, tries={}, open={}, crowds={}); f = self.folder / FILE
        try:
            v = json.loads(f.read_text(encoding='utf-8'))
            if v['v'] != VERSION or not all(type(v[k]) is type(fresh[k]) for k in fresh) or not all(isinstance(i, str) for k in ('paused', 'removed') for i in v[k]): raise ValueError
            whole = lambda *n: all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in n)
            if not all(isinstance(q, list) and whole(*q) for q in v['crowds'].values()): raise ValueError
            if not all(set(c) == {'fired', 'mended', 'failed', 'last'} and whole(*c.values()) for c in v['counts'].values()) or not all(len(t) == 3 and whole(*t[:2]) and isinstance(t[2], bool) for t in v['tries'].values()) \
                    or not all(ORIGIN.fullmatch(o) and set(w) == {'rule', 'room', 'turn', 'revision', 'at'} and isinstance(w['revision'], int) and whole(w['at']) for o, w in v['open'].items()): raise ValueError
        except FileNotFoundError: v = fresh
        except OSError: v = fresh; self._say_plain('failed', 'What DENBOX AI repaired before could not be read. All situations are looked after as in a new copy. Look under Preferences whether you had switched one off.')
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError):
            with contextlib.suppress(OSError): os.replace(f, self.folder / ASIDE)
            v = fresh; self._say_plain('failed', 'The record of what DENBOX AI repaired was damaged. It was set aside, and all situations are looked after as in a new copy. If you had switched one off, switch it off again in Preferences.')
        self.boot = v['boot'] + 1; self.paused, self.removed, self.counts, self.open = set(v['paused']), set(v['removed']), v['counts'], v['open']
        self.tries = collections.OrderedDict((k, list(t)) for k, t in v['tries'].items()); self.dirty = True
        for i, q in v['crowds'].items():
            if i in self.all and self.all[i]['many']: self.crowds[i, ''] = collections.deque(q, maxlen=self.all[i]['many']['count'])
        looks = {r['id'] for r in self.on['outcome.open']}; self.tries = collections.OrderedDict((k, t) for k, t in self.tries.items() if k.split('|')[0] not in looks)   # every start may look anew
        for origin, w in list(self.open.items()):   # from the last time: looked at once, never repeated
            self.say('outcome.open', origin, revision=w['revision'], room=w['room'], turn=w['turn'], restart=True)

    def _snapshot(self):
        self.dirty = False; self.wrote = self.clock()
        return json.dumps(dict(v=VERSION, boot=self.boot, paused=sorted(self.paused), removed=sorted(self.removed), counts=self.counts, tries=dict(list(self.tries.items())[-500:]), open=self.open, crowds={i: list(q) for (i, who), q in self.crowds.items() if who == ''}))

    def save(self):
        """Writes what must outlive the app. False if the disk did not take it: then it is tried again with the next tick()."""
        with self.disk:
            with self.lock: text = self._snapshot()
            new = self.folder / (FILE + '.new')
            try:
                fd = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, 'w', encoding='utf-8') as f: f.write(text); f.flush(); os.fsync(f.fileno())
                os.replace(new, self.folder / FILE); return True
            except OSError: self.dirty = True; return False

    # ------------------------------------------------------------ kinds and rules
    def _index(self):
        self.on, self.off, self.wake = (collections.defaultdict(list) for _ in range(3))
        for r in self.all.values():
            self.on[r['on']].append(r)
            for k in r['unless']: self.off[k].append(r['id'])
            for k in r['wakes']: self.wake[k].append(r['id'])
        self.lives = {k: max((r['life'] + r['settle'] for r in self.on[k]), default=LIFE) for k in self.kinds}

    def kind(self, name, fields):
        """A later feature brings its own kind of event. fields: {name: 'bool', 'int', 'float' or a list of words}. The same once more changes nothing; other fields under a known name are an error."""
        got = _fields(name, fields)
        with self.lock:
            if self.kinds.get(name, got) != got: raise ValueError('There is already an event “%s” with other fields.' % name)
            self.kinds[name] = got; self.lives.setdefault(name, LIFE)

    def rule(self, rule, words={}):
        """And its own rule, in the form of triggers.json. words: {'may': {name: plain words}, …} for names that triggers.json does not have. It is switched like the others."""
        with self.lock:
            more = {k: {**words.get(k, {}), **self.words.get(k, {})} for k in ('reads', 'may', 'proof', 'said')}; got = check(rule, self.kinds, more)
            if self.all.get(got['id'], got) != got: raise ValueError('There is already a rule “%s”.' % got['id'])
            self.words = more; self.all[got['id']] = got; self._index()

    def rules(self):
        """Every rule in plain words, for Preferences."""
        w, out = self.words, []
        with self.lock:
            for i, r in self.all.items():
                c = self.counts.get(i, {})
                does = [w['may'][m] for m in r['may']]
                out.append(dict(id=i, group=r['group'], about=GROUPS[r['group']], title=r['title'], reads=[w['reads'][k] for k in r['reads']], does=does, proof=w['proof'][r['proof']], most=r['most'],
                                fails=r['then']['say'], model=r['wants_model'], on=i not in self.paused and i not in self.removed, removed=i in self.removed, fired=c.get('fired', 0), mended=c.get('mended', 0), last=c.get('last', 0)))
        return out

    def _pick(self, which): return [i for i, r in self.all.items() if which in (i, r['group'], '*')]

    def _switch(self, which, where, on):
        with self.lock:
            got = self._pick(which)
            for i in got: (where.add if on else where.discard)(i)
            for i in got if on else []: self._forget(lambda r, e: r == i)
        self.save(); return bool(got)

    def pause(self, rule, on=True):
        """on: it rests. False: it works again. rule: its id, the letter of a group, or '*'. What it had begun ends now."""
        return self._switch(rule, self.paused, on)

    def remove(self, rule):
        """Takes it away until restore()."""
        return self._switch(rule, self.removed, True)

    def restore(self, rule):
        with self.lock:
            for i in self._pick(rule): self.paused.discard(i)
        return self._switch(rule, self.removed, False)

    # ------------------------------------------------------------ what the app says
    def say(self, kind, origin, revision=0, room=None, turn=None, parent=None, **seen):
        """Something was seen. Returns the id of the event, or None if it does not count (left says why). parent: the id of the event it comes from. An origin that began with a parent keeps it."""
        try:
            with self.lock: return self._say(kind, origin, revision, room, turn, parent, seen)
        except Exception: self.left['error'] += 1; return None   # bookkeeping must never cost an answer

    def _say(self, kind, origin, revision, room, turn, parent, seen):
        now, number = self.clock(), lambda v: isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 2 ** 53
        if kind not in self.kinds: self.left['kind'] += 1; return None
        if not isinstance(origin, str) or not ORIGIN.fullmatch(origin) or not number(revision): self.left['origin'] += 1; return None
        spec, clean = self.kinds[kind], {}
        for k, v in seen.items():
            got = _fits(spec[k], v) if k in spec else None
            if got is None: self.left['field'] += 1
            else: clean[k] = got
        newest = self.revs.get(origin)
        if newest and kind in LOOKS: revision = max(revision, newest[0])
        elif newest and (revision < newest[0] or revision == newest[0] and newest[1]): self.left['closed' if revision == newest[0] else 'old'] += 1; return None
        if newest and revision > newest[0]: self._forget(lambda r, e: e['origin'] == origin)
        if not newest or revision > newest[0]: self._keep(self.revs, origin, [revision, False])
        job = next((j for j in self.running.values() if j.event['origin'] == origin), None)
        parent = parent or getattr(self.here, 'event', None) or (job and job.event['id']) or self.lines.get(origin)
        above = self.ids.get(parent) if parent else None
        if parent and self.lines.get(origin) is None and not (above and above['origin'] == origin): self._keep(self.lines, origin, parent)
        was = self.last.get((kind, origin)); was = was if was and was['revision'] == revision else None
        if was and was['seen'] == clean and 0 <= now - was['at'] < DOUBLE:
            self.left['double'] += 1
            for r in self.on[kind] if kind in self.on else (): r['many'] and r['many']['by'] == 'origin' and self._weigh(r, was, now)   # only who counts how often it happens hears of it
            return was['id']
        if was: event = dict(was, seen=clean, at=now, until=now + self.lives[kind])
        else:
            hops = above['hops'] + 1 if above else HOPS + 1 if parent else 0   # a line whose beginning is forgotten is not carried on
            event = dict(id='e%d.%d' % (self.boot, next(self.count)), kind=kind, origin=origin, room=room if number(room) else None, turn=turn if number(turn) else None, revision=revision, at=now, seen=clean,
                         refs={k: v for k, v in (('room', room), ('turn', turn)) if number(v)}, parent=parent, hops=hops, until=now + self.lives[kind], did=set())   # did: the rules that started for it
        self._keep(self.last, (kind, origin), event); self._keep(self.ids, event['id'], event)
        for i in self.off.get(kind, ()):
            if i not in (r['id'] for r in self.on.get(kind, ())): self.waits.pop((i, origin), None)
        for i in self.wake.get(kind, ()):
            for (rule, _), w in self.waits.items():
                if rule == i: w[0] = min(w[0], now)
        if kind == 'action.unknown': self.open[origin] = dict(rule='', room=event['room'], turn=event['turn'], revision=revision, at=int(now)); self.dirty = True   # said by a desk of the app: from here on nothing repeats it
        while len(self.open) > 5 * OPEN: del self.open[next(iter(self.open))]; self.left['open_full'] += 1
        if event['hops'] > HOPS: self.left['hops'] += 1; return event['id']
        for r in self.on.get(kind, ()): self._weigh(r, event, now)
        return event['id']

    @staticmethod
    def _keep(where, key, value):
        where[key] = value; where.move_to_end(key)
        while len(where) > KNOWN: where.popitem(last=False)

    def _weigh(self, r, e, now):
        """Whether a rule wants this event, and from when on."""
        i, at = r['id'], (r['id'], e['origin'])
        if i in self.paused or i in self.removed: return
        if not self._wants(r, e): self.waits.pop(at, None); return
        if e['parent'] and self._led(r, e) or self._asked(r, e): self.left['itself'] += 1; return
        if e['origin'] in self.open and r['effect'] != 'none': self.left['open'] += 1; return
        if m := r['many']:
            key = (i, {'origin': e['origin'], 'room': e['room'], 'kind': ''}[m['by']]); crowd = self.crowds.get(key) or collections.deque(maxlen=m['count']); crowd.append(now); self._keep(self.crowds, key, crowd)
            if len(crowd) < m['count'] or now - crowd[0] > m['seconds']: return
            crowd.clear()
        if any(j.rule['id'] == i and j.event['origin'] == e['origin'] for j in self.running.values()): return   # it is being looked after
        t = self._tried(i, e, now)
        if t[0] >= r['most']: self.left['enough'] += 1; return
        due = max(now + r['settle'], t[1] + r['wait'] if t[0] else 0); old = self.waits.get(at)
        if old and r['on'] not in r['unless']: due = min(due, old[0])   # the first one counts; only a rule that waits for silence begins to count anew
        self.waits[at] = [due, e, now + r['settle'] + r['life'], old[3] if old else False]
        if len(self.waits) > WAITING: self.waits.popitem(last=False); self.left['full'] += 1

    def _wants(self, r, e):
        """Whether what was seen is a case for this rule and no exclusion holds, or could hold."""
        if holds(r['when'], e['seen']) is not True: return False
        never = holds({'any': r['never_when']}, e['seen']) if r['never_when'] else False
        if never is None: self.left['unsure'] += 1; self.unsure[r['id']] = sorted(set().union(*map(asks, r['never_when'])) - set(e['seen']))
        return never is False

    def _led(self, r, e):
        """Whether this rule, or another one that asks the model by itself, started something further up in the line of this event. A line whose beginning is forgotten counts as yes."""
        up = e['parent']
        for _ in range(HOPS + 1):
            if not up: return False
            p = self.ids.get(up)
            if not p or r['id'] in p['did'] or r['asks_model'] and any(self.all[i]['asks_model'] for i in p['did'] if i in self.all): return True
            up = p['parent']
        return True

    def _asked(self, r, e):
        """One message is asked again by itself for one reason only, whatever else is seen of it."""
        return r['asks_model'] and any(o['asks_model'] and o is not r and self.tries.get('%s|%s|%d' % (o['id'], e['origin'], e['revision']), (0,))[0] for o in self.all.values())

    def _tried(self, rule, e, now):
        """[tries, when the last one began, whether its end was told] for this rule, origin and revision."""
        key = '%s|%s|%d' % (rule, e['origin'], e['revision']); t = self.tries.get(key)
        if t and t[1] > now: t[1] = now   # the clock was set back
        if not t or now - t[1] > self.all[rule]['anew']: t = [0, 0, False]
        self.tries[key] = t; self.tries.move_to_end(key)
        while len(self.tries) > KNOWN: self.tries.popitem(last=False)
        return t

    def _forget(self, which):
        """Everything that waits, runs or was asked for the events that which(rule, event) names does not count any more."""
        for k in [k for k, w in self.waits.items() if which(k[0], w[1])]: del self.waits[k]
        for k in [k for k, q in self.questions.items() if which(q[1]['id'], q[0])]: del self.questions[k]
        for j in self.running.values():
            if which(j.rule['id'], j.event): j.over.set()

    def close(self, origin, done=False):
        """It is over: stopped, taken over by the person, or deleted; done: it came to its proper end. 'room:3' ends everything of that chat. An effect that is open outside stays open.
        Whoever stops what a repair began stops the repair too; its proper end is what the repair waits for."""
        if not isinstance(origin, str) or not ORIGIN.fullmatch(origin): return False
        with self.lock:
            newest = self.revs.get(origin); self._keep(self.revs, origin, [newest[0] if newest else 0, True])
            room = int(origin[5:]) if re.fullmatch(r'room:\d+', origin) else None; above = None if done else self.ids.get(self.lines.get(origin))
            self._forget(lambda r, e: e['kind'] not in LOOKS and (e['origin'] == origin or room is not None and e['room'] == room or above and e['id'] == above['id']))
        return True

    # ------------------------------------------------------------ the timer of the app
    def pending(self):
        """Seconds until tick() has something to do, or None: then no timer is needed."""
        with self.lock:
            now = self.clock(); at = [w[0] for w in self.waits.values()] + [t + GATHER for i, t in self.spoke.items() if i in self.held] + [j.began + j.rule['seconds'] + 30 for j in self.running.values()]
            if self.dirty: at.append(self.wrote + 5)
            return 0 if self.out else max(0, min(at) - now) if at else None

    def tick(self, busy=False):
        """Starts what is due. busy: the person is being answered, so rules that can wait do. It never raises: the timer of the app must go on."""
        try: self._tick(busy)
        except Exception: self.left['error'] += 1

    def _tick(self, busy):
        now, jobs = self.clock(), []
        with self.lock:
            for j in self.running.values(): j.began = min(j.began, now)   # the clock was set back
            late = [j for j in self.running.values() if now - j.began > j.rule['seconds'] + 30]
            for key, w in sorted(self.waits.items(), key=lambda x: x[1][0]):
                due, e, until, _ = w; r = self.all[key[0]]
                if due > now: break
                if len(self.running) >= SLOTS: break
                if now > until: del self.waits[key]; self.left['late'] += 1; continue
                if r['yields'] and busy or any(j.event['origin'] == e['origin'] for j in self.running.values()): continue   # one writer for one thing
                if e['origin'] in self.open and r['effect'] != 'none' or r['effect'] == 'outside' and len(self.open) >= OPEN: del self.waits[key]; self.left['open'] += 1; continue
                if self._asked(r, e): del self.waits[key]; self.left['itself'] += 1; continue   # another rule was first
                mine = self.begun.setdefault(r['id'], collections.deque(maxlen=RATE))
                if len(mine) == RATE and 0 <= now - mine[0] < 60 or len(self.hour) == HOURLY and 0 <= now - self.hour[0] < 3600: self.left['held'] += 1; continue   # it stays, and comes later
                del self.waits[key]; mine.append(now); self.hour.append(now); jobs.append(self._start(e, r, r['may'], False, now))
        for j in late: self._over(j, 'unknown', '')   # it may still be at it, so it is not begun again
        self._go(jobs)
        with self.lock: write = self.dirty and not 0 <= self.clock() - self.wrote < 5
        if write: self.save()
        self._speak()

    def _start(self, e, r, names, person, now, choice=None):
        t = self._tried(r['id'], e, now); n = t[0]; t[0] += 1; t[1] = now
        e['did'].add(r['id'])
        c = self.counts.setdefault(r['id'], dict(fired=0, mended=0, failed=0, last=0)); c['fired'] += 1; c['last'] = int(now); self.dirty = True
        shown = {k: copy.copy(v) for k, v in e.items() if k != 'did'}
        j = Job(self, next(self.number), shown, copy.deepcopy(r), n, list(names), person, choice); self.running[j.number] = j
        if r['effect'] == 'outside': self.open[e['origin']] = dict(rule=r['id'], room=e['room'], turn=e['turn'], revision=e['revision'], at=int(now))
        return j

    def _go(self, jobs):
        sure = not any(j.rule['effect'] == 'outside' for j in jobs) or self.save()   # written down first
        for j in jobs:
            if j.rule['effect'] == 'outside' and not sure: self._over(j, 'failed', ''); continue   # it could not be written down, so it did not start
            try:
                with j.within(): self.act(j)
            except Exception: self._over(j, 'unknown' if j.rule['effect'] == 'outside' else 'failed', '')

    def _over(self, job, outcome, by):
        if outcome not in OUTCOMES: outcome = 'failed'
        with self.lock:
            if self.running.pop(job.number, None) is None: return False
            e, r, i, origin, now = job.event, job.rule, job.rule['id'], job.event['origin'], self.clock(); alive = job.alive(); job.over.set(); self.dirty = True
            c, t = self.counts[i], self._tried(i, e, now); key = (i, origin)
            if outcome == 'unknown' and r['effect'] == 'outside':   # said also after Stop, looked at, and never done again
                self.open[origin] = dict(rule=i, room=e['room'], turn=e['turn'], revision=e['revision'], at=int(now)); c['failed'] += 1; self._put(r, e, 'unknown', r['then']['say'], by=by)
                self._say('outcome.open', origin, e['revision'], e['room'], e['turn'], e['id'], dict(restart=False)); return True
            if r['effect'] == 'outside' or e['kind'] in ('outcome.open', 'action.unknown') and outcome in ('mended', 'not_needed'): self.open.pop(origin, None)
            if not alive or outcome == 'stopped': return True
            if job.person and i in self.spoke: self.spoke[i] = now - GATHER   # who pressed a button hears it at once
            if outcome == 'mended': c['mended'] += 1; self._put(r, e, 'mended', r['shown'], by=by)
            elif outcome == 'told': offer, more = self._adds(job); self._put(r, e, 'asks' if offer else 'told', r['then']['say'] if r['wants_model'] else r['shown'] or r['then']['say'], offer, more, by)   # `shown` is then for what the engine put right
            elif outcome == 'asked': self._put(r, e, 'asks', r['then']['say'] or r['shown'], r['then']['offer'], by=by)   # `shown` is then what is said when the pressed button helped
            elif outcome in ('later', 'failed'):
                if outcome == 'later': t[0] = max(0, t[0] - 1)   # it only waited
                new = self.last.get((e['kind'], origin)) or self.ids.get(e['id']); limit = e['at'] + r['settle'] + r['life']
                if new and new['revision'] == e['revision'] and not job.person and t[0] < r['most'] and now + r['wait'] <= limit and i not in self.paused and i not in self.removed and self._wants(r, new): self.waits[key] = [now + r['wait'], new, limit, True]
                else: self._fail(c, t, r, e, by, job)
            elif outcome in ('not_offered', 'unknown'): self._fail(c, t, r, e, by, job)
        return True

    def _adds(self, job):
        """The buttons and the sentence that the engine adds. The buttons of the rule itself go first."""
        say, offer = job.more or ('', ()); own = job.rule['then']['offer']; offer = own or [o for o in offer if not o[1] or o[1] in job.rule['may']]
        return offer if own or any(o[1] for o in offer) else (), say

    def _fail(self, c, t, r, e, by, job):
        c['failed'] += 1
        if job.person: self._put(r, e, 'failed', r['then']['say'], by=by)   # who pressed a button hears how it went, and is not asked the same again
        elif not t[2]: t[2] = True; offer, more = self._adds(job); self._put(r, e, 'asks' if offer else 'failed', r['then']['say'], offer, more, by)

    # ------------------------------------------------------------ what the person reads
    def _say_plain(self, state, text): self.out.append(dict(rule='', group='', title='', say=text, state=state, origin='app', room=None, turn=None, more=0, ask=None, options=[]))

    def _put(self, r, e, state, text, offer=(), more='', by=''):
        """Notes how it went, and what is said about it. A rule speaks once a minute; the others of that minute are counted."""
        now = self.clock(); self.lately.append(dict(at=now, rule=r['id'], group=r['group'], title=r['title'], state=state, by=by, origin=e['origin'], room=e['room'], turn=e['turn']))
        if not text: return
        num = lambda v: self.words['said'].get(v, v.replace('_', ' ')) if isinstance(v, str) else str(round(v)) if abs(v) >= 10 else ('%.1f' % v).removesuffix('.0')
        ask = next(self.number) if offer else None
        v = dict(rule=r['id'], group=r['group'], title=r['title'], say=re.sub(r'\{(\w+)\}', lambda m: num(e['seen'].get(m[1], 'other')), text) + (' ' + more if more else ''), state=state, origin=e['origin'], room=e['room'], turn=e['turn'], more=0, ask=ask, options=[o[0] for o in offer])
        if offer:
            self.questions[ask] = (e, r, [o[1] for o in offer])
            while len(self.questions) > 50: self.questions.popitem(last=False)
        if 0 <= now - self.spoke.get(r['id'], -GATHER) < GATHER: v['more'] = self.held.get(r['id'], {'more': -1})['more'] + 1; self.held[r['id']] = v
        else: self.spoke[r['id']] = now; self.out.append(v)

    def _speak(self):
        with self.lock:
            now = self.clock()
            for i in [i for i in self.held if not 0 <= now - self.spoke[i] < GATHER]: self.spoke[i] = now; self.out.append(self.held.pop(i))
            out, self.out = self.out, []
        for v in out:
            if v['ask'] and v['ask'] not in self.questions: continue   # over meanwhile
            with contextlib.suppress(Exception): self.tell(v)

    def chosen(self, ask, n):
        """The person pressed choice n of a question that told() showed. False if it does not count any more. Only a press comes here, never what a page or a model says."""
        with self.lock:
            q = self.questions.get(ask)
            if not q or isinstance(n, bool) or not isinstance(n, int) or not 0 <= n < len(q[2]): return False
            e, r, names = q
            if names[n] and (len(self.running) >= SLOTS or any(j.event['origin'] == e['origin'] for j in self.running.values()) or e['origin'] in self.open and r['effect'] != 'none'): return False
            del self.questions[ask]
            if not names[n]: return True
            own = self.ids.get(e['id']) or dict(e, did=set()); r = dict(r, effect='local' if r['effect'] == 'none' else r['effect']); jobs = [self._start(own, r, [names[n]], True, self.clock(), n)]
        self._go(jobs); self._speak(); return True

    def known(self, origin, happened=None):
        """Somebody has found out what became of an open effect. From now on its origin may be touched again."""
        with self.lock: got = self.open.pop(origin, None); self.dirty = self.dirty or bool(got)
        if got: self.save()
        return bool(got)

    def opened(self):
        """Effects of which it is not known whether they happened: [dict(origin, rule, room, turn, at)]."""
        with self.lock: return [dict(w, origin=o) for o, w in self.open.items()]

    def seen_lately(self):
        """The last things that were looked after, the newest first, without any content."""
        with self.lock: return [dict(v) for v in reversed(self.lately)]

    def end(self):
        """The app closes. What runs does not count any more; what is open outside is written down."""
        with self.lock: self._forget(lambda r, e: True)
        return self.save()
