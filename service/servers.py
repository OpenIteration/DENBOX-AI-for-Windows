"""Answers from Ollama or LM Studio, when the person already runs one of them on this PC and has connected it in Preferences, Model.

What is said to them, and how little is believed of what they say, is in the shared part (upstream/servers.py): it follows no redirect and uses no proxy.
This file adds what is different on Windows: only a program on this PC, the key in the Windows Credential Manager, a Stop that works while the program is
silent, and the words. Nothing is searched for, and nothing is asked before the person has pressed Connect. The other program can keep what it gets or
pass it on, so the chats that stays() names are never sent."""
import contextlib, functools, http.client, pathlib, queue, runpy, socket, sqlite3, sys, threading, time, types

import engine, macparts, vault

CAN = frozenset(('text', 'stop'))   # as in backends.ENGINES
HERE = ('http://127.0.0.1:', 'http://[::1]:')
LOCAL = dict(case='This chat is or was part of a legal case', knowledge='This chat holds answers from your Knowledge documents', agent='This chat holds what the agent did and read', voice='This chat holds spoken words', lost='The record of this chat was damaged, so what was private in it is not known any more')
MENDED = 'This chat comes from a damaged history. A text may stand in the wrong message, and deleted text may be back. So it stays on this PC until you have looked through it and pressed “Allow this chat”.'
INSTEAD = ', and another program could keep that or pass it on, so nothing was sent. Choose a model file in Preferences, Model, or start a new chat.'
THOUGHT = 8192   # tokens more for a model that thinks before it answers and cannot be told not to. Otherwise nothing is left for the answer
asking = threading.local()   # `model`: the Model whose answer this thread hears


class Trouble(ValueError):
    """The text is for the person."""


class Line(http.client.HTTPConnection):
    """A connection that Stop can end from another thread."""
    def connect(self):
        super().connect()
        if model := getattr(asking, 'model', None):
            model.line = self.sock
            if model.ended.is_set(): model.cut()


def reasons(rows, model):
    """Whether LM Studio says that this model thinks unless it is told not to. It cannot be told here."""
    about = next((m.get('capabilities') for m in rows if m['key'] == model), None)
    can = about.get('reasoning') if isinstance(about, dict) else None
    return can.get('default') != 'off' if isinstance(can, dict) else bool(can)


@functools.cache
def shared():
    part = runpy.run_path(str(pathlib.Path(__file__).resolve().parent.parent / 'upstream/servers.py'))
    own = part['Link']._open.__globals__
    own['http'] = types.SimpleNamespace(client=types.SimpleNamespace(HTTPConnection=Line, HTTPException=http.client.HTTPException))
    class Studio(part['LMStudio']):
        def _all(self): self.rows = super()._all(); return self.rows
        def look(self, model): return super().look(model) | dict(reasons=reasons(self.rows, model))
    part['KINDS']['lmstudio']['link'] = Studio
    return part


@functools.cache
def keys(): return vault.Vault()


def here(e): return str(e).replace('this Mac', 'this PC').replace('Preferences, Models', 'Preferences, Model')


def told(do):
    """Turns what the shared part says into words for this app."""
    @functools.wraps(do)
    def with_words(*a, **more):
        try: return do(*a, **more)
        except (shared()['ServerError'], vault.Trouble) as e: raise Trouble(here(e)) from None
    return with_words


def kind_of(kind):
    if not isinstance(kind, str) or kind not in shared()['KINDS']: raise Trouble('Unknown program.')
    return shared()['KINDS'][kind]


def account(kind): return 'server.' + kind


@told
def place(kind, text):
    """The address, if it is one of this PC. A name is not looked up: today it can lead here, and tomorrow somewhere else."""
    port = kind_of(kind)['port']
    where, _ = shared()['address'](text, port)
    if not where.startswith(HERE): raise Trouble(f'DENBOX AI for Windows connects only to a program on this PC. Write its address like 127.0.0.1:{port}.')
    return where


def connection(kind):
    """The link to a connected program. The address is checked again, because the file could have been changed."""
    name, c = kind_of(kind)['name'], shared()['connections']().get(kind)
    if not c: raise Trouble(f'DENBOX AI is not connected to {name}. Connect it in Preferences, Model.')
    return shared()['link'](kind, place(kind, c['address']), keys().get(account(kind)) or '')


def offered(link): return dict(version=link.version(), models=[m | dict(why=here(m['why'])) for m in link.models()])


# ---- What the page asks for. The first three speak with the program, which can take a while, so they belong on a thread of their own.

@told
def connect(kind, text, key=''):
    """Tries the address. Nothing is written down yet: keep() does that with what this returns."""
    where, key = place(kind, text), str(key or '').strip()
    if key and not (key.isascii() and key.isprintable() and ' ' not in key and len(key) <= 400): raise Trouble('That does not look like a key.')
    link = shared()['link'](kind, where, key)
    return dict(kind=kind, where=where, key=key, **offered(link))


@told
def models(kind):
    return offered(connection(kind))


@told
def choose(kind, model):
    """The record of the chosen model, after asking the program about it."""
    link, model = connection(kind), str(model)[:200]
    link.look(model)
    return dict(runtime=kind, model=model, address=link.where)


@told
def keep(found):
    """A key belongs to the connection it was entered for, so an older one goes. It is saved first: without it there is no connection."""
    kind = found['kind']
    keys().put(account(kind), found['key']) if found['key'] else keys().drop(account(kind))
    shared()['_keep'](shared()['connections']() | {kind: dict(address=found['where'], confirmed=False)})
    return state(kind) | dict(version=found['version'], models=found['models'])


@told
def forget(kind):
    kind_of(kind)
    shared()['forget'](kind)
    keys().drop(account(kind))


def state(kind):
    v = shared()['state'](kind)
    try: v['token'] = bool(v['key'] and v['address'] and keys().get(account(kind)))
    except vault.Trouble: v['token'] = False
    return v


def states(): return [state(k) for k in shared()['KINDS']]


def fault(entry):
    """What is wrong with the record of a chosen model of another program, or ''. Only the records are looked at, and nothing is asked."""
    if set(entry) != {'runtime', 'model', 'address'} or not all(isinstance(v, str) and v for v in entry.values()): return 'The record of the chosen model is damaged, so nothing was sent. Choose a model again.'
    kind = entry['runtime']
    name, c = kind_of(kind)['name'], shared()['connections']().get(kind)
    if not c: return f'DENBOX AI is not connected to {name} any more. Connect it again in Preferences, Model, or choose another model there.'
    try: place(kind, c['address'])
    except Trouble: return f'The address of {name} is damaged. Disconnect it in Preferences, Model, and connect it again.'
    return '' if c['address'] == entry['address'] else f'The address of {name} was changed. Choose its model again in Preferences, Model.'


# ---- The answer

def stays(db, room):
    """Why nothing of this chat may go to another program, or ''."""
    row = db.execute('select local,temp from rooms where id=?', (room,)).fetchone()
    if not row: return 'This chat is gone, so nothing was sent.'
    if row[1]: return 'A temporary chat is to leave nothing behind' + INSTEAD.replace('that', 'it')
    if row[0] == 'mended': return MENDED + ' Nothing was sent.'
    if row[0]: return LOCAL.get(row[0].split(' ')[-1], LOCAL['case']) + INSTEAD   # 'mended case': it stays also when it is allowed
    if db.execute('select 1 from turns where room=? and not known', (room,)).fetchone(): return 'This chat holds messages from an old version, a restored backup or an imported file, so it is not certain where their text came from' + INSTEAD
    if db.execute("select 1 from turns where room=? and (attached not in ('[]','') or files not in ('[]','') or extract<>'')", (room,)).fetchone(): return 'This chat holds files' + INSTEAD
    return ''


def allowing(db, room):
    """Beside the reason why a chat was not sent: the button that allows it, when the damaged history is all that holds it."""
    row = db.execute('select local from rooms where id=?', (room,)).fetchone()
    return dict(allow=room) if row and row[0] == 'mended' else {}


def private(room):
    """The same right before something is sent, from the history itself: the chat may have become part of a legal case meanwhile."""
    db = sqlite3.connect(pathlib.Path('history.db').resolve().as_uri() + '?mode=ro', uri=True)
    try: return stays(db, room)
    except (sqlite3.Error, UnicodeError): return 'The chat could not be checked for what has to stay here, so nothing was sent.'
    finally: db.close()


def broken(end, said):
    """Why an answer that ended with this word is no whole one, as the Mac app says it, or ''. NAME stands for who answered. Half an answer is never given as a whole one."""
    v, word = shared(), end.lower()
    if word in v['WHOLE'] | v['FULL']: return ''
    if v['RULES'].search(end): return 'NAME stopped this answer because of its content rules.' if said else 'NAME gave no answer because of its content rules. The same question will probably end the same way.'
    return 'NAME ended this answer before it was finished%s.' % (', because of an error' if word in ('error', 'unknown', 'other', 'null') else ' (%s)' % v['plain'](end, 40))


class Model:
    """A model in the other program, with the calls of guard.Model that an answer uses."""
    UNREAD = 'The answer of the other program could not be read.'

    def __init__(self, entry, room): self.entry, self.room, self.ended, self.line = entry, room, threading.Event(), None
    def alive(self): return True

    def close(self):
        """Ends the answer at once and closes the connection, which is how both programs are told to stop."""
        self.ended.set()
        self.cut()
        return True

    stop = close

    def cut(self):
        if self.line:
            with contextlib.suppress(OSError): self.line.shutdown(socket.SHUT_RDWR)

    vary = 0.0   # see engine.Model.stream()

    def stream(self, messages, limit, think=False, vary=0.0):
        """engine.Step for each step. The program is heard on a thread of its own, so that Stop never waits for it: it can be silent for minutes while it loads the model."""
        heard, self.vary = queue.SimpleQueue(), vary
        threading.Thread(target=self.hear, args=(messages, int(limit), bool(think), heard.put), daemon=True).start()
        while True:
            try: step = heard.get(timeout=.1)
            except queue.Empty: step = ''
            if self.ended.is_set(): raise engine.Stopped()   # also when the closed connection was heard first
            if step == '': continue
            if step is None: return
            if isinstance(step, Exception): raise step
            yield step

    def hear(self, messages, limit, think, say):
        asking.model = self
        try:
            for step in self.steps(messages, limit, think): say(step)
        except Trouble as e: say(engine.EngineError(str(e)))
        except Exception as e:   # only the kind, never the text of the chat
            if not self.ended.is_set(): print('answer:', type(e).__name__, file=sys.stderr, flush=True)
            say(engine.EngineError(self.UNREAD))
        finally: say(None)

    @told
    def begun(self, messages, limit, think):
        """Asks without a word of the chat first: is it the program, and does it still have this model, on this PC? Then the chat is checked once more."""
        if bad := fault({k: self.entry[k] for k in ('runtime', 'model', 'address')}): raise Trouble(bad)
        link = connection(self.entry['runtime'])
        entry = self.entry | link.look(self.entry['model'])
        if why := private(self.room): raise Trouble(why)
        if self.ended.is_set(): raise Trouble('Stopped.')
        if entry.get('reasons'): limit += THOUGHT
        return link, link.steps(entry, messages, limit, self.vary, think), limit

    def steps(self, messages, limit, think):
        link, steps, limit = self.begun(messages, limit, think)
        split, n, size, end, last, clock, said = shared()['Inline'](), 0, 0, None, {}, None, False
        try:
            for thought, text, end, last in steps:
                more, text = split(text, end is not None)   # some models leave their reasoning in the text
                for part, thinking in ((thought + more, True), (text, False)):
                    if not part: continue
                    n, size, clock, said = n + 1, size + len(part), clock or time.monotonic(), said or not thinking
                    yield engine.Step(part, thinking, max(n, last.get('tokens') or 0), last.get('speed') or (n / max(.01, time.monotonic() - clock) if n > 1 else 0.0), last.get('read') or 0)
                if end is None and (n > limit + 64 or size > limit * 40 + 10000): end = 'length'   # it does not keep to the length it was given
                if end: break
            if end is None: raise link.fail(shared()['LOST'])
            if why := broken(end, said): raise link.fail(why)
        except shared()['ServerError'] as e: raise Trouble(here(e)) from None
        finally: steps.close()
        yield engine.Step('', False, last.get('tokens') or n, last.get('speed') or 0.0, last.get('read') or 0, end.lower() in shared()['FULL'])
