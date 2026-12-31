"""What the page and the host say to each other about the built-in engine (docs/ENGINE_PAGE.md), and which finished answers stand on the page.
One action, `engine`, with an op and its args. Everything is checked in both directions: do(x, host) takes the message of the page, looks at every argument, calls host.<op>(**args) and looks at the
answer. An op the host has no function for is refused in words. What the host tells the page by itself goes through told(v). Only the standard library, no clock, no macOS: Windows uses the same file."""
import math, re


class Wrong(ValueError):
    """The text is for the person."""


class maybe:
    """This, or nothing: the page then says “Not known”."""
    def __init__(self, of): self.of = of


class upto(str):
    """A text of at most so many letters, and not an empty one."""
    def __new__(cls, n): s = str.__new__(cls, 'text up to %d' % n); s.most = n; return s


ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,79}'); WHOLE = 2 ** 53   # beyond it the page can no longer count exactly
NOT_HERE = 'This part of the DENBOX engine is not in this version of DENBOX AI.'
SCOPES = ('task', 'chat', 'project', 'person', 'app'); SERVICES = ('huggingface', 'ollama', 'lmstudio')
VIEW = dict(
    engine=dict(state=('working', 'resting', 'checking', 'waiting', 'missing', 'broken', 'off', 'unknown'), why=maybe(str), model=maybe(str), bytes=maybe(int), memory=maybe(int), context=maybe(int), deep=maybe(dict(name=str, bytes=maybe(int), here=bool)), revision=maybe(str)),
    rules=maybe([dict(id=ID, group=('A', 'B', 'C', 'D', 'E', 'F'), title=str, notices=str, may=str, model=bool, state=('on', 'off', 'removed'))]),
    lately=maybe(dict(since=maybe(float), noticed=maybe(int), solved=maybe(int), asked=maybe(int), open=maybe(int), lines=[dict(at=float, text=str)])),
    allowed=maybe(dict(research=bool, outside=bool, training=bool)),
    service=maybe(dict(name=str, model=maybe(str), told=maybe(str), missing=str, free=bool)),   # name '': none is chosen. missing: why it could not be asked, or ''
    trouble=maybe(str),   # what could not be written down or read, in one sentence. It stands on top until it is put right
    waiting=maybe([dict(id=ID, question=str, at=float, until=float, state=('waiting', 'sending', 'unknown'))]),
    memory=maybe([dict(id=ID, scope=SCOPES, where=maybe(str), text=str, when=maybe(str), source=maybe(str), why=maybe(str), at=maybe(float), on=bool, used=maybe(int), edit=bool)]),
    procedures=maybe([dict(id=ID, name=str, when=maybe(str), state=('candidate', 'proven', 'used', 'retired'), tried=maybe(int), worked=maybe(int), version=maybe(str), on=bool)]),
    workflows=maybe([dict(id=ID, name=str, does=str, at=maybe(float), used=maybe(int))]),
    knowledge=maybe([dict(id=ID, claim=str, source=maybe(str), fetched=maybe(float), until=maybe(float), old=bool)]),
    examples=maybe([dict(id=ID, title=str, source=maybe(str), at=maybe(float))]),
    versions=maybe([dict(id=ID, name=str, at=maybe(float), state=('active', 'before', 'kept', 'rejected'), note=maybe(str))]))
MADE = dict(did=maybe([dict(text=str, by=('code', 'small', 'deep', 'person'), state=('done', 'failed', 'unknown'), at=maybe(float))]), sources=maybe([dict(name=str, place=maybe(str), at=maybe(float))]),
            outside=maybe([dict(provider=str, purpose=str, at=maybe(float), cost=maybe(str), chars=maybe(int))]), uncertain=maybe([str]), helped=maybe(bool), remember=maybe(bool), train=maybe(bool))
OFFER = dict(id=ID, turn=int, room=int, text=str, project=maybe(str))
OUTSIDE = dict(id=ID, mark=ID, what=('ai', 'web'), provider=str, model=maybe(str), place=str, told=maybe(str), purpose=str, cost=maybe(str), parts=[dict(title=str, text=str)], left=[str])
# op → what the page sends with it, and what comes back
OPS = dict(
    drawn=(dict(turn=int, revision=int, chars=int), dict(known=bool)),
    open=({}, dict(offers=[OFFER], outside=maybe(OUTSIDE))),
    view=({}, VIEW),
    made=(dict(turn=int, room=int), MADE),
    rule=(dict(id=ID, do=('on', 'off', 'remove', 'restore')), VIEW),
    allow=(dict(what=('research', 'outside', 'training'), on=bool), VIEW),
    services=({}, dict(rows=[dict(kind=SERVICES, name=str, place=str, here=bool, models=[dict(model=str, company=maybe(str))])])),
    service=(dict(kind=(*SERVICES, 'none'), model=maybe(upto(200)), company=maybe(upto(80))), VIEW),
    free=(dict(on=bool), VIEW),
    withdraw=(dict(id=ID), VIEW),
    along=(dict(room=int, text=upto(12000)), dict(rows=[dict(id=ID, text=str, on=bool)])),
    leave=(dict(id=ID, room=int, out=bool), dict(said=str)),
    memory=(dict(id=ID, do=('on', 'off', 'forget')), VIEW),
    memorytext=(dict(id=ID, text=upto(300)), VIEW),
    export=({}, dict(saved=bool)),
    procedure=(dict(id=ID, do=('on', 'off', 'forget')), VIEW),
    workflow=(dict(id=ID, do=('forget',)), VIEW),
    knowledge=(dict(id=ID, do=('forget',)), VIEW),
    example=(dict(id=ID), dict(id=ID, mark=ID, title=str, parts=[dict(title=str, text=str)])),
    examplesay=(dict(id=ID, mark=ID, ok=bool), VIEW),
    version=(dict(to=ID), VIEW),
    keep=(dict(id=ID, where=('here', 'project', 'always', 'no')), dict(said=str)),
    mark=(dict(turn=int, room=int, what=('helped', 'remember', 'train'), on=bool), MADE),
    outside=(dict(id=ID, mark=ID, ok=bool), dict(said=str)))
TELLS = dict(offer=OFFER, outside=OUTSIDE, gone=ID, changed=bool)


def faults(v, shape, at=''):
    """Where v is not what the shape says, in short words for the log: names of fields, never what stands in them."""
    if isinstance(shape, maybe): return [] if v is None else faults(v, shape.of, at)
    if isinstance(shape, dict):
        if type(v) is not dict: return [(at or 'it') + ' is no object']
        return ['%s.%s is missing' % (at, k) for k in shape if k not in v] + ['%s has a field too many' % (at or 'it') for k in v if k not in shape] + [f for k in shape if k in v for f in faults(v[k], shape[k], at + '.' + k)]
    if isinstance(shape, list): return [f for i, x in enumerate(v) for f in faults(x, shape[0], '%s[%d]' % (at, i))] if type(v) is list else [at + ' is no list']
    if isinstance(shape, tuple): return [] if type(v) is str and v in shape else [at + ' is not one of the words']
    if isinstance(shape, upto): return [] if type(v) is str and v.strip() and len(v) <= shape.most else [at + ' is no ' + shape]
    if shape is ID: return [] if type(v) is str and ID.fullmatch(v) else [at + ' is no id']
    if shape is int: return [] if type(v) is int and 0 <= v < WHOLE else [at + ' is no whole number']
    if shape is float: return [] if type(v) in (int, float) and math.isfinite(v) and v >= 0 else [at + ' is no number']
    return [] if type(v) is shape else [at + ' is no ' + ('yes or no' if shape is bool else 'text')]


def do(x, host):
    op, args = x.get('op'), x.get('args')
    if type(op) is not str or op not in OPS or faults(args, OPS[op][0]): raise Wrong('That was not understood, so nothing was done.')
    work = getattr(host, op, None)
    if work is None: raise Wrong(NOT_HERE)
    v = work(**args); bad = faults(v, OPS[op][1])
    if bad: print('engine page, %s: %s' % (op, '; '.join(bad[:8])), flush=True); raise Wrong('The DENBOX engine gave an answer that this page cannot read.')
    return v


def told(v):
    """What the host tells the page by itself: exactly one of TELLS."""
    bad = ['it is not one thing'] if type(v) is not dict or len(v) != 1 or next(iter(v)) not in TELLS else faults(v, {k: TELLS[k] for k in v})
    if bad: raise ValueError('; '.join(bad))
    return v


class Drawn:
    """Which finished answers the page has really drawn. saved() when an answer was written, asks() goes to the page with every chat, confirm() when the page says that it stands there, look() once a
    second. Seconds count only while the person could see it: a hidden window or another open chat is no fault. An answer that does not come is named twice at most, so nothing goes round in circles."""
    def __init__(self, late=8): self.late, self.open, self.done, self.written = late, {}, {}, {}
    def saved(self, turn, text):
        self.written[turn] = r = self.written.get(turn, 0) + 1; self.done.pop(turn, None); self.open.pop(turn, None); self.open[turn] = dict(turn=turn, revision=r, chars=len(text or ''), waited=0, tries=0)
        while len(self.open) > 200: self.open.pop(next(iter(self.open)))   # chats that nobody opened
        while len(self.written) > 2000: self.written.pop(next(iter(self.written)))
    def asks(self): return [[v['turn'], v['revision']] for v in self.open.values()]
    def confirm(self, turn, revision, chars):
        v = self.open.get(turn)
        if not v or (v['revision'], v['chars']) != (revision, chars): return False
        del self.open[turn]; self.done[turn] = revision
        while len(self.done) > 200: self.done.pop(next(iter(self.done)))
        return True
    def stands(self, turn):
        """True: confirmed. False: not yet. None: nothing is known about it."""
        return True if turn in self.done else False if turn in self.open else None
    def look(self, where):
        """where(turn): 'here' when its chat is open in a window that can be seen, 'away', or 'gone'. Gives back what is late now, with the number of times that was said."""
        late = []
        for t, v in list(self.open.items()):
            at = where(t)
            if at == 'gone': del self.open[t]
            elif at != 'here': v['waited'] = 0
            elif v['tries'] < 2:
                v['waited'] += 1
                if v['waited'] >= self.late: v['waited'] = 0; v['tries'] += 1; late.append({k: v[k] for k in ('turn', 'revision', 'chars', 'tries')})
        return late
