"""The one door every press, key, typed text and opened page goes through, and the record of what came of it.

A step reaches an app or the web only if, at that moment, the task is neither stopped nor paused, its limits are not used up, and there is
an unused permission for exactly this step. The intention is on disk before the step is sent. Afterwards the result is judged from what
the window shows, never from what the model says:
  verified   the window shows the effect
  unknown    it was sent, but nothing shows whether it worked (or the answer never came)
  failed     it was sent or tried, and the window shows that it did not work
  canceled   it was not sent
  declined   the owner said no
The record holds no typed text, only its length. It stays on this Mac. What became of each step stands in the ledger (ledger.py): begun before it is sent, confirmed only when the effect was read back, unknown otherwise.
"""
import contextlib, datetime, hashlib, json, math, os, pathlib, posixpath, re, runpy, secrets, threading, time, unicodedata, urllib.parse

P = pathlib.Path
FOLDER = 'agent-journal'
KEEP = 30 * 86400
ACTIONS, SECONDS = 40, 900   # one task: steps that change something, and working time without the waits for the owner
FRESH = 60                   # seconds a permission stays usable
VERSION = 1


class Refused(Exception):
    """The step was not sent."""


NO, ALREADY = 'The owner declined this.', 'The owner already declined this and was not asked again.'


def refusal(says):
    """The owner's own no. It is marked as one, because the words of any other reason can hold the name of a file or a page."""
    e = Refused(says)
    e.declined = True
    return e


def nothing(says):
    e = Refused(says)
    e.nothing = True
    return e


def plain(text):
    return re.sub(r'\W+', ' ', str(text)).strip().lower()


def shape(text):
    """What a window shows, without the numbers that are handed out anew at each reading."""
    return re.sub(r'\[\d+ ', '[', text or '')


def mark(text):
    return hashlib.sha256(shape(text).encode()).hexdigest()[:16]


# ---- what a step from the model must look like. It is used exactly as it came or not at all: nothing is guessed, cut short or corrected
class Malformed(Exception):
    """The step is not used. Says why, in words for the model and the owner."""


TURNS = re.compile('[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]')   # invisible marks that make text show in another order than it is


def _whole(low, high):
    def take(v):
        if type(v) is not int and not (isinstance(v, str) and re.fullmatch(r'[0-9]{1,6}|\[[0-9]{1,6}\]', v)):
            raise Malformed('has to be one whole number, like 12')
        v = int(v.strip('[]')) if isinstance(v, str) else v
        if not low <= v <= high:
            raise Malformed('has to be a number from %d to %d' % (low, high))
        return str(v)
    return take


def _percent(v):
    if type(v) not in (int, float) and not (isinstance(v, str) and re.fullmatch(r'[0-9]{1,3}(\.[0-9]{1,4})?%?', v)) or not 0 <= float(v.rstrip('%') if isinstance(v, str) else v) <= 100:
        raise Malformed('has to be a number from 0 to 100')
    return v.rstrip('%') if isinstance(v, str) else str(v)


def _text(most, free=False):
    """free: what is typed into a field. It may be empty and have several lines."""
    def take(v):
        if not isinstance(v, str):
            raise Malformed('has to be text')
        if len(v) > most:
            raise Malformed('is too long. It can have {:,} characters at most'.format(most))
        if TURNS.search(v) or any(unicodedata.category(c) in ('Cc', 'Cs', 'Zl', 'Zp') and not (free and c in '\n\t') for c in v):
            raise Malformed('holds control characters')
        if not free and not v.strip():
            raise Malformed('is empty')
        return v
    return take


def _one(*words):
    def take(v):
        if not isinstance(v, str) or v.lower() not in words:
            raise Malformed('has to be one of these: ' + ', '.join(words))
        return v.lower()
    return take


KEYS = ('return', 'escape', 'tab', 'space', 'up', 'down', 'left', 'right', 'page up', 'page down', 'home', 'end')


def _key(v):
    """One key by its name, or a shortcut such as command+shift+n."""
    *mods, key = v.lower().split('+') if isinstance(v, str) else ('',)
    if len(set(mods)) < len(mods) or not set(mods) <= {'command', 'shift', 'option', 'control'} or key not in KEYS and not (re.fullmatch(r'[a-z0-9,./;=\[\]-]', key) and {'command', 'control'} & set(mods)):
        raise Malformed('has to be one of these: %s. Or a shortcut with command, shift, option and control before one key, like command+n' % ', '.join(KEYS))
    return '+'.join((*mods, key))


NUMBER, PART, SKILL, LOOK = (True, _whole(0, 999999)), (False, _whole(1, 999999)), dict(name=(True, _text(200))), dict(question=(True, _text(500)))
STEPS = dict(   # the tools of agentworker.py: {input: (needed, check)}
    Browse=dict(open_page=dict(address=(True, _text(2000))), read_page=dict(part=PART), click=dict(number=NUMBER), type_text=dict(number=NUMBER, text=(True, _text(5000, True))), press_enter=dict(number=NUMBER), go_back={}, look=LOOK),
    Computer=dict(list_apps={}, use_app=dict(app=(True, _text(200))), read_app=dict(part=PART), press=dict(number=NUMBER), type_text=dict(number=NUMBER, text=(True, _text(20000, True))),
                  scroll=dict(number=NUMBER, direction=(True, _one('up', 'down', 'left', 'right', 'top', 'bottom'))), adjust=dict(number=NUMBER, direction=(True, _one('up', 'down')), times=(False, _whole(1, 20))),
                  pick_item=dict(number=NUMBER, item=(True, _text(200))), right_click=dict(number=NUMBER, item=(True, _text(200))), double_click=dict(number=NUMBER), drag=dict(number=NUMBER, to=NUMBER), wait=dict(seconds=(False, _whole(1, 30))),
                  read_menu=dict(menu=(False, _text(300))), choose_menu=dict(menu=(True, _text(300))), press_key=dict(key=(True, _key)),
                  look=LOOK, read_picture={}, press_place=dict(across=(True, _percent), down=(True, _percent), what=(True, _text(120)))))
EYES = ('look', 'press_place')   # tools for a model that reads pictures. Without it, where something is would be a guess


def wellformed(mode, call, sees=True, given=None):
    """The inputs of one step outside the project, checked. given: the numbers in the newest text the model got. Raises Malformed."""
    count, name, args = call.get('count', 1), call.get('name'), call.get('args')
    if count != 1:
        raise Malformed('Send one step at a time, then wait for its result.' if count else 'The step could not be read. Send it again in the form of a tool call.')
    form = SKILL if name == 'use_skill' else STEPS[mode].get(name) if isinstance(name, str) else None
    if form is None:
        raise Malformed('There is no such tool here.')
    if not sees and name in EYES:
        raise Malformed('This model reads text only, so it gets no pictures and cannot point at a place in one. Use the names and numbers in the text.')
    if not isinstance(args, dict):
        raise Malformed('The inputs of this tool could not be read.')
    if more := [k for k in args if k not in form]:
        raise Malformed('This tool has no input “%s”.' % re.sub(r'[^\w-]', '?', str(more[0]))[:40])
    out = {}
    for k, (needed, check) in form.items():
        if k in args:
            try:
                out[k] = check(args[k])
            except Malformed as e:
                raise Malformed('“%s” %s.' % (k, e))
        elif needed:
            raise Malformed('The input “%s” is missing.' % k)
    if given is not None and any(k in out and out[k] not in given for k in ('number', 'to')):
        raise Malformed('“number” is not in the newest text you got. Read it again and use a number from there.')
    return out


ENTRY = dict(confirmed='verified', cancelled='canceled')   # the words of the ledger in those of this file
BESIDE = dict(write='file', overwrite='file', delete='file', send='message', buy='order', signin='form', connection='form')   # what a step is in the ledger. Everything else is a step in an app or on a page
SEND = 'send. sending. *senden *schick envoy envia envío invia verzend verstuur skicka sende. *отправ *надісла 送信 发送 發送 보내기 전송 भेज gönder wyślij odeslat إرسال שלח'   # the button beside a message
SENDING = SEND + ''' submit. post. publish. share. reply. forward. invite. *einreich *veröffentlich posten. teilen. antworten. weiterleiten *einladen publier. partager. répondre. soumettre. transférer. inviter. public. publicar. compartir. compartilhar. responder. reenviar. invitar.
    inoltra pubblica. condividi. rispondi. plaatsen. delen. beantwoorden. dela. svara. publicera. svar. publiser *опубликова *ответить *поделиться 投稿 返信 共有 提交 发布 回复 게시 답장 paylaş udostępnij'''   # its effect is with somebody else, so no look at the window can show that it arrived
_books = []


MOVES = re.compile(r'(?:shift\+)?(?:tab|escape|up|down|left|right|page up|page down|home|end)')   # keys that only move about in a window. Any other can delete, save or press what is selected


def sends(text, only=False):
    """Whether these words on a control say that something goes to somebody else. only: the button Send itself, not one for sharing, answering or posting."""
    return bool((SENDS_ if only else SENDS).search(LABELS['words'](text)))


def books():
    """ledger.py, read when a step is written into it for the first time."""
    if not _books: _books.append(runpy.run_path(str(pathlib.Path(__file__).resolve().with_name('ledger.py'))))
    return _books[0]


def known_as(title, where, op):
    """A step in words that may be shown again long after: no address, no name of a person's mailbox, and of a long text on a control only its start."""
    if op == 'open' and '/' in title: title = 'Open a page'   # the site stands in `where`
    return re.sub(r'\S+@\S+', '…', re.sub(r'“([^”]{40})[^”]+”', '“\\1…”', title if plain(where) in plain(title) else '%s, %s' % (title, where)))


class Journal:
    """One file per task: one line when a step is about to be sent, one when its result is known. ledger: what became of a step that stands there too is said there alone (ledger.py)."""
    ledger = None

    def __init__(self, folder=FOLDER, clock=time.time):
        self.folder, self.clock, self.lock = P(folder), clock, threading.Lock()

    def file(self, run):
        return self.folder / ('%d.jsonl' % int(run))

    def write(self, run, **line):
        data = json.dumps(dict(line, v=VERSION, at=round(self.clock(), 3)), ensure_ascii=False).encode() + b'\n'
        with self.lock:
            self.folder.mkdir(mode=0o700, exist_ok=True)
            f = os.open(self.file(run), os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0), 0o600)
            try:
                os.write(f, data)
                os.fsync(f)
            finally:
                os.close(f)

    def steps(self, run, rows=None):
        """The steps of a task in order. One without a result was cut short: whether it happened is unknown. rows: the ledger, if it was read already."""
        out, there = {}, {}
        try:
            lines = self.file(run).read_text(errors='replace').splitlines()
        except OSError:
            return []
        for line in lines:
            with contextlib.suppress(ValueError, KeyError, TypeError):
                v = json.loads(line)
                if v['what'] == 'intent':
                    out[v['key']] = dict({k: v.get(k) for k in ('key', 'at', 'op', 'title', 'where', 'risk', 'engine')}, state='unknown', evidence='The task was cut short before the result was known.', took=None)
                    if v.get('entry'): there[v['key']] = v['entry']
                elif v['key'] in out:
                    out[v['key']].update({k: v.get(k) for k in ('state', 'evidence', 'took')})
        if there:
            rows = self.rows() if rows is None else rows
            for key, entry in there.items():
                r = rows.get(entry) or {}; is_ = 'canceled' if r.get('state') == 'failed' and (r.get('proof') or {}).get('kind') == 'unsent' else ENTRY.get(r.get('state'), r.get('state')); is_ = is_ if is_ in ('verified', 'failed', 'canceled') else 'unknown'
                if out[key]['state'] != is_ and not (is_ == 'canceled' and out[key]['state'] == 'declined'): out[key].update(state=is_, evidence='The record of what was done does not show how this ended.' if is_ == 'unknown' else out[key]['evidence'])
        return list(out.values())

    def played(self, run):
        """Whether keys were allowed in a game for this task, which has no steps of its own."""
        try: return '"what": "play"' in self.file(run).read_text(errors='replace')
        except OSError: return False

    def rows(self):
        try: return {r['id']: r for r in self.ledger.all()} if self.ledger else {}
        except Exception: return {}   # it cannot be read: then nothing in it is proven

    def open_end(self, run):
        """The last step, if nothing was written about its result."""
        steps = self.steps(run)
        return steps[-1] if steps and steps[-1]['took'] is None else None

    def all(self):
        runs = sorted((int(p.stem) for p in self.folder.glob('*.jsonl') if p.stem.isdigit()), reverse=True) if self.folder.is_dir() else []
        rows = self.rows() if runs else {}
        return [dict(run=r, steps=s) for r in runs if (s := self.steps(r, rows))]

    def forget(self, run):
        with contextlib.suppress(OSError):
            self.file(run).unlink()

    def clear(self):
        for p in [*self.folder.glob('*.jsonl')] if self.folder.is_dir() else []:
            self.forget(p.stem)

    def prune(self):
        for p in [*self.folder.glob('*.jsonl')] if self.folder.is_dir() else []:
            with contextlib.suppress(OSError):
                if self.clock() - p.stat().st_mtime > KEEP:
                    p.unlink()


class Hold(threading.Event):
    """Pauses a task. Counts the pauses, so that one which is already over is noticed too: what was allowed before it counts no more."""
    n = 0

    def set(self):
        self.n += not self.is_set()
        super().set()


PAUSED = 'The owner paused the task here and may have changed something, so this was not done. Look at the window again before going on.'


class Gate:
    """Guards one task. `stop` is the event that ends it, `hold` the one that pauses it."""
    def __init__(self, stop, journal=None, run=0, hold=None, actions=ACTIONS, seconds=SECONDS, clock=time.monotonic, engine='', ledger=None, room=None):
        self.stop, self.hold = stop, hold or Hold()
        self.at, self.person = self.hold.n, lambda: False   # person(): pauses the task if somebody has just used the app by hand
        self.journal, self.run, self.engine, self.clock = journal, run, engine, clock
        self.actions, self.seconds, self.began, self.waited = actions, seconds, clock(), 0
        self.used, self.n, self.grant, self.receipt, self.tried, self.doubts, self.held = 0, 0, None, None, {}, {}, 0
        self.looks, self.past, self.easy = 0, set(), False   # looks: how often a window or page was read. past: (title, where) of steps of an earlier run of this task whose outcome nobody knows. easy: the next step only shows, hides or sorts, as the owner allowed for the whole task
        self.ledger, self.room, self.yes, self.plan = ledger, room, None, ''; self.led = ''   # led: the entry of a form of webforms.py that is open right now, and that this step belongs to. yes: what the person pressed last in this step, (the line they saw, its id). plan: the id of their yes to a whole plan

    # ---- before a step
    def check(self):
        """Before anything is done, and once more in the last moment before it is sent. Waits while the task is paused and refuses afterwards."""
        self.person()
        if self.stop.is_set():
            raise nothing('Stopped.')
        if self.hold.is_set() or self.hold.n != self.at:
            began = self.clock()
            while self.hold.is_set() and not self.stop.is_set():
                self.stop.wait(.05)
            self.waited += self.clock() - began
            self.grant, self.held, self.at = None, self.held + 1, self.hold.n
            raise nothing('Stopped.' if self.stop.is_set() else PAUSED)

    def limits(self):
        if self.used >= self.actions:
            raise Refused('This task has used all its %d steps. Finish now and say what is done and what is not.' % self.actions)
        if self.clock() - self.began - self.waited > self.seconds:
            raise Refused('This task has used all its time (%d minutes). Finish now and say what is done and what is not.' % (self.seconds // 60))

    @contextlib.contextmanager
    def owner(self):
        """Time spent waiting for the owner does not count as working time."""
        began = self.clock()
        try:
            yield
        finally:
            self.waited += self.clock() - began

    def pressed(self, line=''):
        """The person pressed the button for this line just now. Returns the id of that press."""
        self.yes = (line, 'button:%d-%s' % (self.run, secrets.token_hex(8))); return self.yes[1]

    def permit(self, op, title, where, risk='ordinary', same='', often=1, kind='', **bound):
        """One use, for exactly this step, for a short time. Given only by the rules in browse.py and control.py.
        often: how often in a row the plan that the owner agreed to has it. Otherwise it may be sent a second time without a visible effect only after a new look, and if the owner says so.
        same: what else tells this step from another one of the same name, such as where a link leads. kind: what it is in the ledger, if the words on the control do not say it, such as Return in an app that sends."""
        self.grant = dict(op=op, bound=bound, until=self.clock() + FRESH, title=title, where=where, risk=risk, same=same, kind=kind, often=max(2, min(int(often), 40)), meant=int(often) > 1, easy=self.easy); self.easy = False
        line, press = self.yes or ('', ''); self.yes = None   # a press is the receipt of the one step it was shown for. Behind any other step it stands as the yes that this permission comes from
        self.grant.update(receipt=press if press and line == title else 'gate:%d-%s' % (self.run, secrets.token_hex(8)), under='' if press and line == title else press)

    def doubtful(self, title, where):
        """True if the same step was sent before in this task and nobody knows whether it worked."""
        return (plain(title), plain(where)) in self.past or any(v['state'] == 'unknown' for k, v in self.tried.items() if k[:2] == (plain(title), plain(where)))

    def looked(self):
        """The window or page was read just now."""
        self.looks += 1

    def remember(self, steps):
        """The steps of an earlier run that this one goes on with: what nobody knows the outcome of there is in doubt here too."""
        self.past |= {(plain(s['title']), plain(s['where'])) for s in steps if s['state'] == 'unknown'}

    def again(self, g, op, spot):
        """A step that may have happened already is not simply repeated. First somebody looks again; then the owner decides, unless a second time does no harm or their plan has it several times."""
        last = self.tried.get(spot)
        if not self.doubtful(g['title'], g['where']): return
        if last and last['state'] == 'unknown' and last['looks'] == self.looks and self.looks: raise nothing('I can’t tell whether this worked the last time: %s. Look at the window first, then decide whether it is still needed.' % g['title'])
        if not (op in ('open', 'back', 'fill') or g['risk'] == 'open' or g['easy'] or g['meant'] or g['receipt'].startswith('button:')):
            raise Refused('I can’t tell whether this worked the last time: %s. Only the owner can decide whether it is done again. Finish and say that it is not confirmed.' % g['title'])

    # ---- the step
    def effect(self, op, values, send, before='', judge=None):
        """Sends one step and returns the answer. `judge(answer)` gives (state, evidence) from what is visible afterwards."""
        g, self.grant, self.receipt = self.grant, None, None
        self.check()
        self.limits()
        if not g or g['op'] != op or any(values.get(k) != v for k, v in g['bound'].items()):
            raise Refused('There is no permission for this step, so it was not done.')
        if self.clock() > g['until']:
            raise Refused('The permission for this step is too old. Look at the window again and ask once more.')
        spot = (plain(g['title']), plain(g['where']), g['same'])
        last = self.tried.get(spot)
        if last and last['before'] == mark(before) and last['times'] >= g['often']:
            raise Refused('The same step was already done twice from this same state without getting further. Do something else, or finish and say what is in the way.')
        # Sent twice and never confirmed: a third time could send the same message again, however the window looks and whichever way
        # leads to it (by number, by text in the picture or by place). Moving about in a window and looking something up do no such harm.
        harmless = op in ('scroll', 'adjust', 'search', 'read') or op == 'key' and values.get('key') != 'return' and not g['kind']
        if not harmless and self.doubts.get(spot, 0) >= g['often']:
            raise Refused('This was already sent twice and nothing shows whether it worked. Doing it again could repeat it, so it was not done. Do not try another way. Finish and say that it is not confirmed.')
        if not harmless: self.again(g, op, spot)
        self.n += 1
        key = '%d-%d' % (self.run, self.n)
        kind = g['kind'] or BESIDE.get(op) or ('message' if g['risk'] == 'grave' and op not in ('fill', 'open', 'back') and sends(' '.join(re.findall('“([^”]*)”', g['title'])) or g['title']) else 'app')
        # A page or a search that the person was asked about can do more than show something, or carries private words out.
        entry = self.enter(kind, g, op, values, before) if self.ledger and not self.led and op != 'scroll' and not (op in ('search', 'read') and g['risk'] != 'asked') and not (op == 'key' and not g['kind'] and MOVES.fullmatch(str(values.get('key')))) else None
        try: self.note(what='intent', key=key, op=op, title=g['title'], where=g['where'], risk=g['risk'], engine=self.engine, seen=mark(before) if before else '', **(dict(entry=entry) if entry else {}))
        except BaseException: self.settle(entry, kind, 'canceled', 'The record could not be written.', before); raise
        times = last['times'] + 1 if last and last['before'] == mark(before) else 1
        self.tried[spot] = dict(before=mark(before), times=times, state='unknown', looks=self.looks)
        began, state, evidence, moved, beyond = self.clock(), 'unknown', 'No answer came, so it is not known whether this happened.', False, False; sent = False
        try:
            if self.stop.is_set():
                state, evidence = 'canceled', 'Stopped before it was sent.'
                raise Refused('Stopped.')
            self.used += 1
            answer = send(); sent = True; self.tried[spot]['looks'] = self.looks
            state, evidence = 'unknown', 'It was sent. Nothing visible shows whether it worked.'
            if judge:
                try: state, evidence, *more = judge(answer)
                except Exception as e: evidence = 'It was sent, but then nobody could look at the result: ' + str(e)[:200]; raise
                moved = state == 'verified' or bool(more)
                if state == 'verified' and kind not in ('app', 'file') and (entry or kind == 'message'): state, evidence, beyond = 'unknown', evidence + ' That does not show whether it arrived.', True
            return answer
        except Exception as e:
            if getattr(e, 'nothing', False) and not sent:   # the window was checked and nothing was pressed. After the step was sent, no such word counts
                state, evidence = 'canceled', str(e)
                self.used -= 1
            raise
        finally:
            if not self.settle(entry, kind, state, evidence, before) and state in ('verified', 'failed'): state, evidence = 'unknown', evidence + ' This could not be written down.'
            self.tried[spot]['state'] = state
            if not sent: self.tried[spot]['looks'] = self.looks
            if last and last['state'] == 'unknown' and state in ('canceled', 'failed'): self.tried[spot].update(state='unknown', looks=last['looks'])   # that the second try came to nothing says nothing about the first
            if state == 'verified': self.past.discard(spot[:2])
            self.doubts[spot] = self.doubts.get(spot, 0) + (state == 'unknown' and not moved)
            self.receipt = dict(key=key, title=g['title'], state=state, evidence=evidence, moved=moved, took=round(self.clock() - began, 3), **(dict(beyond=True) if beyond else {}))
            with contextlib.suppress(OSError):
                self.note(what='result', **self.receipt)

    def enter(self, kind, g, op, values, before):
        """Writes a step into the ledger as begun. If that is refused or cannot be written, the step is not done."""
        # The numbers of a reading are new each time, so they do not count; the look of the window does: the next message is another one. A task that the person starts again is one too.
        what = dict(run=self.run, op=op, title=g['title'], where=g['where'], same=g['same'], seen=mark(before) if before else '', **{k: v for k, v in g['bound'].items() if k in ('value', 'choice', 'key', 'path', 'url', 'what', 'mods')})
        try: return self.ledger.begin(kind, known_as(g['title'], g['where'], op), books()['digest'](what), g['receipt'], room=self.room, task=self.run, under=g['under'])
        except Exception as e: raise nothing(str(e) if type(e).__name__ in ('Refused', 'Unwritten', 'Twice', 'Doubt') else 'This could not be written down on this computer, so it was not done.') from e

    def settle(self, entry, kind, state, evidence, before):
        """How it ended, with what was read back as the proof. False: that could not be written, and then it is not known."""
        if not entry: return True
        with contextlib.suppress(Exception):
            if state == 'canceled': self.ledger.fail(entry, books()['proof']('unsent', evidence))
            elif state in ('verified', 'failed') and kind != 'order': getattr(self.ledger, 'confirm' if state == 'verified' else 'fail')(entry, books()['proof']('file' if kind == 'file' else 'control', [evidence, mark(before)]))
            else: self.ledger.lose(entry, 'not seen'); return state != 'verified'
            return True
        with contextlib.suppress(Exception): self.ledger.lose(entry, 'not written')
        return False

    def declined(self, title, where):
        """The owner said no. That belongs in the record too."""
        self.n += 1
        key = '%d-%d' % (self.run, self.n)
        if self.ledger:
            with contextlib.suppress(Exception):
                d = books()['digest'](dict(run=self.run, n=self.n, title=title, where=where)); i = self.ledger.propose('app', known_as(title, where, ''), d, room=self.room, task=self.run); self.ledger.show(i, d); self.ledger.cancel(i, 'declined')
        with contextlib.suppress(OSError):
            self.note(what='intent', key=key, op='ask', title=title, where=where, risk='', engine=self.engine)
            self.note(what='result', key=key, state='declined', evidence='You said no, so this step was not done.', took=0)

    def note(self, **line):
        if self.journal:
            self.journal.write(self.run, **line)


# ---- a game. A permission of its own kind: one yes for one bounded session of playing, and good for nothing else
GAMEKEYS = frozenset('a b c d e f g h i j k l m n o p q r s t u v w x y z 0 1 2 3 4 5 6 7 8 9 f1 f2 f3 f4 f5 f6 f7 f8 f9 f10 pad_0 pad_1 pad_2 pad_3 pad_4 pad_5 pad_6 pad_7 pad_8 pad_9 up down left right space return escape tab backspace shift right_shift ctrl right_ctrl alt right_alt '
                 'comma period slash semicolon quote minus equals left_bracket right_bracket backslash grave'.split())   # the names of gamewire.py (tests/test_play.py compares them). The command key is not among them
AXES, CLICKS = ('mouse_x', 'mouse_y', 'wheel', 'pointer'), ('mouse_left', 'mouse_right', 'mouse_middle')
CEILING = dict(minutes=15, hold_ms=250, rate=60, step=200, tries=10)   # nothing that is asked for, or said yes to, goes beyond these
# What proves that such an end was reached: a sign of the first kind, and one of the second that agrees with it. Kinds of the verifier of gameplay.py; what a model, a guide or a page says is none of them.
PROOF = dict(result=[['result'], ['objective', 'calm', 'parked', 'counter', 'board']], checkpoint=[['checkpoint', 'objective'], ['zone', 'counter', 'checkpoint', 'parked', 'objective']], zone=[['zone'], ['parked', 'objective', 'calm']], landed=[['landed'], ['calm', 'counter', 'zone', 'result']], solved=[['result'], ['board', 'calm', 'objective', 'counter']])
NAY = frozenset('not dont never no none nothing without nicht kein keine keinen nie ohne sin nunca ni ne pas jamais sans non mai senza nao sem'.split())   # an answer with one of these says the opposite of the one without it
# Taking and leaving, in the forms of the languages of the app: “nimm ihn mit in den Hof” is what the game calls “Mit in den Hof nehmen”. The verb alone names no answer, but it must not speak for another one.
VERBS = dict(take=re.compile(r'(?:tak(?:e|es|ing)|bring|bringe?n?|carry|nimm|nimmst|nehmen?|mitnehmen|mitbringen|trage?n?|llev\w*|tom(?:a|ar|alo|arlo)|cog(?:e|er|elo|erlo)|prend(?:s|re|s-le)?|prenez|emport\w*|emmen\w*|prendi\w*|porta\w*|leva\w*)'), leave=re.compile(r'(?:leav(?:e|es|ing)|lass|lasse?n?|lasst|dej(?:a|e|ar)\w*|laiss\w*|lasci\w*|deix\w*)'))
SLEPT = 3   # seconds that the clock on the wall may run ahead of ours before it counts as sleep


class Play:
    """One yes for one session in one game: this program, this start of it, this window, these keys and axes, these skills, so many minutes and tries, and what may be saved. It gives leases to the native helper, and only those: it has no
    permit() and no effect(), so it can never press a button in an ordinary app, and a Gate can never give a lease. Every end, for whatever reason, is for good: going on takes a new yes. Letting go of the keys is never refused, and never waits for this."""
    BOUND = ('window', 'pid', 'started', 'app')
    ENDS = ('verified', 'failed', 'unknown', 'stopped')

    def __init__(self, stop, journal=None, run=0, clock=time.monotonic, engine='Game', wall=None):
        self.stop, self.journal, self.run, self.clock, self.engine = stop, journal, run, clock, engine; self.wall, self.ahead = wall or clock, 0; self.held, self.holding = {}, threading.Lock()   # holding: only for the keys that may be down, and never while something is written down
        self.scope = self.lease = self.over = None; self.shut = False; self.n = self.revision = 0; self.tried = {}; self.used = set(); self.gone = {}; self.lock = threading.RLock()

    @staticmethod
    def plan(target, keys=(), axes=(), buttons=(), skills=(), minutes=10, tries=3, saves='no', long_keys=(), hold_ms=250, rate=60, step=0, theirs=(), their_mouse=False, kept=(), ends_at='result', words='', proof=None, named=(), anew=False):
        """The scope as it stands on the card. Refuses what is not a plain key, axis or button, and cuts nothing off in silence. theirs, their_mouse: what the person goes on using themselves; it is never pressed for them. kept: the same by the names of the controls,
        whose keys may only be known later. ends_at, words: where it ends, and what the person said the screen shows then; proof: what counts as that, from the table above. named: the answers that the person gave beforehand to a question of the story, [dict(about, answer)]; every other question is theirs. anew: the person asked that the game or a level begins again, which can cost what was reached: good for one time."""
        whole = lambda v: type(v) is int and v > 0
        if not isinstance(target, dict) or not all(whole(target.get(k)) for k in ('window', 'pid', 'started')) or not isinstance(target.get('app'), str) or not target['app'].strip(): raise Refused('The game window is not known for sure, so nothing can be pressed in it.')
        if any(isinstance(v, (str, bytes)) for v in (keys, axes, buttons, long_keys, theirs, skills, kept)): raise Refused('The controls have to be named one by one.')
        keys, axes, buttons, long_keys, theirs, skills, kept = (list(dict.fromkeys(map(str, v))) for v in (keys, axes, buttons, long_keys, theirs, skills, kept)); their_mouse = bool(their_mouse) or 'camera' in kept
        if bad := [k for k in keys + long_keys + theirs if k not in GAMEKEYS] + [a for a in axes if a not in AXES] + [b for b in buttons if b not in CLICKS] + [k for k in kept if not re.fullmatch('[a-z_]{1,30}', k)]: raise Refused('This is not a control that can be allowed: %s.' % ', '.join(bad))
        if bad := [k for k in long_keys if k not in keys]: raise Refused('Only a key that is allowed can be held for longer: %s.' % ', '.join(bad))
        if both := [k for k in keys if k in theirs] + (axes + buttons if their_mouse else []): raise Refused('This stays with you, so it cannot be allowed: %s.' % ', '.join(both))
        if not keys + axes + buttons or not all(s.strip() for s in skills) or not skills: raise Refused('Nothing to press, or nothing to do, was named.')
        if type(minutes) not in (int, float) or not 0 < minutes <= CEILING['minutes']: raise Refused('More than allowed: minutes.')
        for name, v in (('tries', tries), ('hold_ms', hold_ms), ('rate', rate), ('step', step)):
            if type(v) is not int or not (name != 'step' or bool(axes)) <= v <= CEILING[name]: raise Refused('More than allowed: %s.' % name)
        if ends_at not in PROOF or not isinstance(words, str) or len(words) > 80 or proof not in (None, PROOF[ends_at]): raise Refused('It is not clear where it ends.' if ends_at not in PROOF else 'That is not a permission of this kind.')
        if not isinstance(named, (list, tuple)) or len(named) > 4 or not all(isinstance(n, dict) and set(n) == {'about', 'answer'} and all(isinstance(v, str) and len(v) <= 200 for v in n.values()) and n['answer'].strip() for n in named): raise Refused('It is not clear which answer was named for a question of the story.')
        if type(anew) is not bool: raise Refused('It is not clear whether the game may begin again.')
        if saves not in ('no', 'game itself'): raise Refused('What happens to saves is not clear.')   # saving or loading by hand is never part of a yes
        return dict(target={k: target[k] for k in Play.BOUND}, keys=keys, axes=axes, buttons=buttons, long_keys=long_keys, skills=skills, minutes=minutes, tries=tries, saves=saves, hold_ms=hold_ms, rate=rate, step=step, theirs=theirs, their_mouse=their_mouse, kept=kept, ends_at=ends_at, words=words, proof=json.loads(json.dumps(PROOF[ends_at])), named=[dict(about=n['about'], answer=n['answer']) for n in named], anew=anew)

    @staticmethod
    def mark(scope): return hashlib.sha256(json.dumps(scope, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def allow(self, scope, shown):
        """After the person pressed the button of the card. shown: mark() of what stood on it."""
        with self.lock:
            if self.scope or self.over: raise Refused('This permission was used already. Ask again.')
            if self.stop.is_set(): raise Refused('Stopped.')
            if shown != self.mark(scope): raise Refused('That is not what the card showed. Ask again.')
            try: same = self.plan(**scope) == scope
            except TypeError: same = False
            if not same: raise Refused('That is not a permission of this kind.')   # it did not come from plan(), so its bounds were never checked
            self.note(what='play', state='allowed', scope=scope); self.scope, self.until = json.loads(json.dumps(scope)), self.clock() + scope['minutes'] * 60; self.ahead = self.wall() - self.clock(); self.revision = 1

    def why(self):
        """Why nothing may be pressed now, or ''."""
        if self.stop.is_set(): return 'Stopped.'
        if self.over: return self.over
        if not self.scope: return 'There is no yes for this game.'
        gap = self.wall() - self.clock(); self.ahead = min(self.ahead, gap)   # set back: from there on
        if gap - self.ahead > SLEPT: self.over = self.over or 'The computer was asleep, so a new yes is needed.'; return self.over
        return 'The time that you allowed is over.' if self.clock() >= self.until else ''

    def refuse(self, why, skill=''): self.quiet(what='play', state='refused', skill=skill, evidence=why); raise Refused(why)

    def counted(self, skill, obstacle):
        """Why this skill may not begin, or ''."""
        s = self.scope
        if skill not in s['skills']: return 'That was not on the card: %s.' % skill
        return 'That was tried %d time%s, as often as you allowed.' % (s['tries'], 's' * (s['tries'] != 1)) if self.spent(skill, obstacle) else ''

    def spent(self, skill, obstacle=''): return bool(self.scope) and self.tried.get(obstacle or 'skill ' + skill, 0) >= self.scope['tries']   # a place that was not named is the skill itself

    def tries(self, skill, obstacle):
        place = obstacle or 'skill ' + skill; self.tried[place] = self.tried.get(place, 0) + 1; return place

    def ended(self, place, state, passed):
        """What the end of a try means for its place: got through, it counts from the beginning, unless the place has a name of its own; broken off by something else, it was no try."""
        if place and state == 'stopped': self.tried[place] = max(0, self.tried.get(place, 0) - 1)
        elif place and passed and place.startswith('skill '): self.tried.pop(place, None)

    # ---- the keys that may be down. Without the lock of the rest: letting go waits for nothing
    @property
    def down(self): return list(self.held)

    def goes(self, key, at=0):
        """Before a key goes out: from here on it may be down. at: the clock of the helper. Gives whether it was so already, for went()."""
        with self.holding: was = key in self.held; self.held[key] = at; return was

    def went(self, key, was, answer):
        """After it. Only a plain refusal takes it off again; a word of the helper that it came up may have been here already, and holds."""
        if not was and answer.get('refused') not in (None, 'unsent', 'lost'):
            with self.holding: self.held.pop(key, None)

    def came(self, answer, whole=True):
        """What the helper said about letting go. whole: it was asked for all of them, so what it does not name is up. No answer changes nothing."""
        if not isinstance(answer, dict) or 'keys' not in answer: return
        stuck, done = answer.get('stuck') or [], answer.get('done_ns') or math.inf   # word of an earlier time says nothing about a key that went down after it
        with self.holding:
            for k in list(self.held):
                if k not in stuck and self.held[k] <= done and (whole or k in answer['keys'] or k in (answer.get('left') or ())): del self.held[k]
            for k in stuck: self.held.setdefault(k, 0)

    def proved(self, evidence, over=False):
        """Whether this shows the end that was agreed: signs of the kinds in the yes, each with what was seen and where it is written down, and two different ones that agree. The words that the person named are enough alone, by themselves or as whole words in a line that was read: it says “...”. Capitals, accents and signs do not count. over: whether it shows that the game itself is over, whatever was agreed."""
        s = self.scope
        if not s or not isinstance(evidence, (list, tuple)) or not evidence or not all(isinstance(e, dict) and isinstance(e.get('kind'), str) and 'value' in e and isinstance(e.get('ref'), str) and e['ref'].strip() for e in evidence): return False
        same = lambda t: ' '.join(re.findall(r'[^\W_]+', ''.join(c for c in unicodedata.normalize('NFKD', str(t)).casefold() if not unicodedata.combining(c)))); kinds = [e['kind'] for e in evidence]
        if kinds == ['text'] and not over: words, line = same(s['words']), re.fullmatch('it says “(.*)”', str(evidence[0]['value']), re.S); return bool(words) and (' %s ' % words in ' %s ' % same(line[1]) if line else same(evidence[0]['value']) == words)
        first, second = PROOF['result'] if over else s['proof']; return set(kinds) <= {*first, *second} and any(a in first and b in second and a != b for a in kinds for b in kinds)

    def begin(self, skill, now, keys=(), axes=(), buttons=(), obstacle='', long_keys=(), theirs=(), known=None):
        """A lease: what the helper gets. now: the window as the helper sees it at this moment. skill: the one thing it is for; '' if several follow each other under it, each opened with part(). theirs: keys that turned out to stay with the person, beside those of the card; this can only take away. known: the key of each control, as far as it was found out. Raises Refused, and then nothing may be pressed."""
        with self.lock:
            why, s = self.why(), self.scope or {}
            if not why and (not isinstance(now, dict) or any(now.get(k) != s['target'][k] for k in self.BOUND)): self.end('The game or its window is not the one that you allowed.'); why = self.over
            if not why and self.lease: why = 'Another part is still at the controls.'
            if not why and self.down: why = 'A key could still be down: %s.' % ', '.join(self.down)
            mine = {k: (known or {}).get(k) for k in s.get('kept', ()) if k != 'camera'}
            if not why and (blind := [k for k, key in mine.items() if key not in GAMEKEYS]): why = 'I do not know which key is yours for this: %s.' % ', '.join(blind)
            if not why: theirs = [*mine.values(), *theirs]
            if not why and skill: why = self.counted(skill, obstacle)
            more = [] if why else [k for k in keys if k not in s['keys']] + [a for a in axes if a not in s['axes']] + [b for b in buttons if b not in s['buttons']] + [k for k in long_keys if k not in s['long_keys'] or k not in keys]
            if not why and (bad := [k for k in theirs if k not in GAMEKEYS or k in keys]): why = 'This stays with you, so it cannot be pressed: %s.' % ', '.join(map(str, bad))
            if more: why = 'These controls were not on the card: %s.' % ', '.join(map(str, more))
            if why: self.refuse(why, skill)
            self.n += 1; lease = dict(id='P%d-%d-%s' % (self.run, self.n, secrets.token_hex(4)), task=str(self.run), revision=self.revision, keys=list(keys), axes=list(axes), buttons=list(buttons), long_keys=list(long_keys), window=s['target']['window'], pid=s['target']['pid'],
                                      started=s['target']['started'], hold_ms=s['hold_ms'], rate=s['rate'], step=s['step'] if axes else 0, seconds=max(0, self.until - self.clock()), theirs=list(dict.fromkeys([*s['theirs'], *theirs])), their_mouse=s['their_mouse'])
            self.note(what='play', state='begun', key=lease['id'], skill=skill, keys=lease['keys'], axes=lease['axes'], buttons=lease['buttons'])   # not written down: not begun
            self.lease = dict(json.loads(json.dumps(lease)), skill=skill, place=self.tries(skill, obstacle) if skill else '')
            if why := self.why(): self.done(lease, 'stopped', why); raise Refused(why)   # it ended while it was being written down
            return lease

    def holds(self, lease): mine = self.lease; return bool(mine) and mine['id'] == lease.get('id') and lease.get('revision') == self.revision and not self.why()   # without the lock: it is asked before every key

    def choice(self, question, answers):
        """Which of the answers on the screen the person named beforehand: its place in the list. Only if one of their entries and one answer fit, by all of its words and with the same yes or no in it. An entry is good for one question. Refused: this one is the person's, as every question of the story that they said nothing about."""
        with self.lock:
            if why := self.why(): self.refuse(why)
            if not isinstance(question, str) or not isinstance(answers, (list, tuple)) or not 2 <= len(answers) <= 9 or not all(isinstance(a, str) and a.strip() for a in answers): self.refuse('It could not be read what the game asks, so that is yours.')
            kinds = lambda ws: {k for k, r in VERBS.items() if any(map(r.fullmatch, ws))}
            plain = lambda t: re.findall(r'[^\W_]+', unmarked(t).casefold().replace('’', "'").replace("n't", ' not')); says = lambda t: {w for w in plain(t) if w not in LITTLE | {'l', 'le', 'la', 'les', 'lo', 'los', 'las', 'il', 'li', 'ihn', 'sie', 'es'} and not kinds([w])}; no_ = lambda t: bool(NAY & set(plain(t)))
            shown = says(' '.join([question, *answers])); fit = []; in_ = lambda w, some: any(w == x or min(len(w), len(x)) > 4 and w[:5] == x[:5] for x in some)   # road and roads, harbour and harbor
            for n, e in enumerate(self.scope['named']):
                if n in self.used or (about := says(e['about'])) and sum(in_(w, shown) for w in about) * 2 < len(about): continue
                own = {w for w in says(e['answer']) if not in_(w, says(question))} or says(e['answer'])   # what the question says itself tells no answer from another
                fit += [(n, i) for i, a in enumerate(answers) if (all(in_(w, says(a)) for w in own) if own else plain(e['answer']) == plain(a)) and no_(a) == no_(e['answer'])]
                if (verb := kinds(plain(e['answer']))) and fit and fit[-1][0] == n and not verb & (its := kinds(plain(answers[fit[-1][1]]))) and (its or any(verb & kinds(plain(a)) for a in answers)): fit.pop()   # “take it to the shelf”, and the game lets it only be left there
            if len(fit) != 1: self.refuse('You named no answer for this question of the story, so it is yours.' if not fit else 'What you said beforehand fits more than one answer, so this is yours.')
            n, i = fit[0]; self.note(what='play', state='named', key=(self.lease or {}).get('id', ''), question=question[:300], answer=answers[i][:300], named=self.scope['named'][n]); self.used.add(n); return i

    def anew(self, line):
        """Before a key goes out that would begin the game or a level again. line: what stands there on the screen. It can cost what the person has reached, so it goes only if they asked for it on the card, and once. Refused: it is theirs. unused(): the key did not go out after all."""
        with self.lock:
            if why := self.why(): self.refuse(why)
            if not self.scope['anew'] or 'anew' in self.used: self.refuse('The game or a level would begin again here (“%s”), and %s.' % (str(line)[:80], 'the one time that you asked for is used' if self.scope['anew'] else 'you did not ask for that'))
            self.note(what='play', state='anew', key=(self.lease or {}).get('id', ''), evidence=str(line)[:300]); self.used.add('anew')

    def unused(self): self.used.discard('anew')

    def part(self, lease, skill, obstacle=''):
        """One skill begins under a lease that is for several. Not on the card, tried too often or not written down: Refused, and then nothing may be pressed for it."""
        with self.lock:
            why = self.why() or ('' if self.holds(lease) else 'These controls were given back.') or ('That was lost %d time%s at the same place, as often as you allowed.' % (self.scope['tries'], 's' * (self.scope['tries'] != 1)) if any(n >= self.scope['tries'] for n in self.gone.values()) else '') or self.counted(skill, obstacle)
            if why: self.refuse(why, skill)
            self.parted(lease, 'unknown'); self.note(what='play', state='part', key=lease['id'], skill=skill); self.lease.update(part=skill, at=self.tries(skill, obstacle))   # the one before it is over in any case

    def lost(self, place):
        """The game was lost at this place, whichever skill was running: one of the tries that were agreed. After the last of them no skill begins any more."""
        with self.lock: self.gone[place] = self.gone.get(place, 0) + 1; self.quiet(what='play', state='lost', key=(self.lease or {}).get('id', ''), place=place, evidence=str(self.gone[place]))

    def parted(self, lease, state, evidence='', passed=False):
        """That skill is over, as the verifier says. passed: it got to its own end, which proves nothing about the game. False: there was none."""
        with self.lock:
            if not self.lease or self.lease['id'] != lease.get('id') or not self.lease.get('part'): return False
            self.ended(self.lease.pop('at', ''), state, passed); self.quiet(what='play', state=state if state in self.ENDS else 'unknown', key=lease['id'], skill=self.lease.pop('part'), evidence=str(evidence)[:300]); return True

    def done(self, lease, state, evidence=''):
        """The end of a lease. state: verified, failed, unknown or stopped, as the verifier says."""
        with self.lock:
            if not self.lease or self.lease['id'] != lease.get('id'): return False
            self.parted(lease, state, evidence); self.ended(self.lease['place'], state, False); skill, self.lease = self.lease['skill'], None; self.quiet(what='play', state=state if state in self.ENDS else 'unknown', key=lease['id'], skill=skill, evidence=str(evidence)[:300]); return True

    def turn(self):
        """What the person said changed the task: every lease and every answer from before is void."""
        with self.lock:
            if self.lease: self.done(self.lease, 'stopped', 'The task was changed.')
            self.revision += 1; return self.revision

    def end(self, why):
        """For good. After a takeover, a fault, or a restart of the app a new yes is needed."""
        why = str(why).strip() or 'This session is over.'
        if not self.over: self.over = why   # at once: a lease that is being written down in another thread at this moment is void too
        with self.lock:
            if self.shut: return
            self.shut = True; self.revision += 1
            if self.lease: self.done(self.lease, 'stopped', self.over)
            self.quiet(what='play', state='over', evidence=self.over)

    def note(self, **line):
        if not self.journal: raise Refused('There is no record of this session, so nothing was pressed.')
        try: self.journal.write(self.run, engine=self.engine, **line)
        except (OSError, ValueError, TypeError): raise Refused('The record of this session cannot be written, so nothing was pressed.')

    def quiet(self, **line):
        """For what ends: a record that cannot be written must not keep a key down."""
        with contextlib.suppress(Exception): self.note(**line)


# ---- a task that works by itself (work.py). One yes at its start covers these harmless kinds of step; everything else is asked about each time
COVER = dict(search='search the web', read='read public web pages', write='write new files in the folder of this task', run='run small AI-written programs on copies of this task’s files, without internet')
SEARCHES = 20   # for one yes on the card. A service of the owner may cost money for each
PLACES = 5      # the first results of a search, which are opened side by side, in their order
ALONE = 5       # results that are opened without a question once the task holds private text: the first of each search, and no more than these
EACH = dict(signin='sign in', send='send or post something', buy='buy something', delete='delete your files', overwrite='change or replace your files',
            command='run a command outside the sandbox', app='use another app on this Mac', connection='use a connected tool that can change something')
SECRET = runpy.run_path(str(pathlib.Path(__file__).resolve().with_name('redact.py')))   # what looks like a key or a password: the same for a task, a chat and a report
LABELS = runpy.run_path(str(pathlib.Path(__file__).resolve().with_name('labels.py')))   # what words say, in many languages: the common rule with browse.py and control.py
SAFE, SENDS, SENDS_ = (re.compile(LABELS['pattern'](x)) for x in (LABELS['PASSWORDS'], SENDING, SEND))
ENDS = ' .,;:!?\'"()/-–—‘’“”„…'       # around a word
BASIC = ENDS + '&%+'                   # signs that say nothing by themselves
SIGNS = set(' +=$€£¥°')                  # of the symbols, those that people search for
USUAL = set("""what which who whom whose when where why how will would can could may might must should shall have has had having if then than so as also just only very much many more most less least some any all each every both other another same such
 there here up down out off over under between into onto through during before after since until while because though per via vs versus or nor now today tonight tomorrow yesterday current currently latest newest recent recently new old still yet already soon next last first second
 day days week weeks weekend month months year years hour hours minute minutes time times date morning evening night monday tuesday wednesday thursday friday saturday sunday january february march april june july august september october november december
 news update updates version release price prices cost costs cheap cheaper cheapest best better good top buy sale offer offers open opening closed close closing hours shop shops store stores near nearby address online weather forecast rain status list compare comparison review reviews official info information guide help
 question answer owner says said say tell know get got make made use used using need find found give go going come see one two three four five ten number about like really way thing things people someone something
 wer was wie wo wann warum welche welcher welches welchen wieviel viel viele mehr weniger auch noch schon jetzt heute morgen gestern abend nacht aktuell aktuelle aktueller aktuelles neu neue neuer neues neueste neuesten letzte letzten nächste nächsten bei bis seit vor nach aus auf an als wenn dann weil dass sich man kann können muss soll will wird werden wurde war waren hat haben hatte gibt es
 dieser diese dieses diesem jede jeder jedes alle alles etwas sehr nur aber doch zum zur beim ab um tag tage woche wochen monat monate jahr jahre uhr zeit stunden montag dienstag mittwoch donnerstag freitag samstag sonntag januar februar märz mai juni juli oktober dezember
 preis preise kosten kostet günstig günstiger günstigste billig billiger beste besten besser gut kaufen geöffnet offen öffnungszeiten geschlossen laden geschäft adresse wetter vorhersage regen nachrichten version stand liste vergleich test frage antwort""".split())   # words that tell nothing about anybody: they may stand in a search though an earlier text holds them


KINDS = ('.txt', '.md', '.csv', '.tsv', '.json')   # files that only show something when they are opened
SHOWN = 60000   # characters of a file that the question before writing it shows
LITTLE = set('a an the of in on at for and or to by with from is are was were be it its this that these those not no never do does did dont don t s i me my we our you your he she his her they them their anybody anyone any anything nothing about ever allowed want again up him please send open search look write read file page web internet '
             'der die das den dem des ein eine einen von vom im am und oder für mit zu ist sind nicht kein keine nein nie wieder nach über nichts bitte ihn ihm ihr ich mein meine wir sie es'.split())   # words that say nothing about what was declined


def _marks():
    """The marks that belong to letters, such as vowels in Hindi, Tamil and Thai, as ranges for a pattern. Those that are never drawn are not among them."""
    out = []
    for n in range(0x300, 0x10000):
        if unicodedata.category(chr(n))[0] != 'M' or LABELS['UNSEEN'].match(chr(n)) or HIDDEN.match(chr(n)): continue
        if out and out[-1][1] == n - 1: out[-1][1] = n
        else: out.append([n, n])
    return ''.join('%s-%s' % (chr(a), chr(b)) for a, b in out)


def fold(text): return unicodedata.normalize('NFKC', str(text)).casefold()


HIDDEN = re.compile('[\u17b4\u17b5\u180b-\u180f\u2065\ufff0-\ufff8\U000e0000-\U000e0fff]')   # further characters that are never drawn, in no group above
MARKS = _marks()


def strange(text):
    """Characters of a search that nobody sees or that are no writing: invisible ones, private and unassigned ones, symbols, loose accents."""
    return [c for c in unicodedata.normalize('NFC', text) if c not in SIGNS and (unicodedata.category(c)[0] in 'CSZ' or LABELS['UNSEEN'].match(c) or LABELS['OVER'].match(c) or HIDDEN.match(c))]


def words(text):
    """The words of a text, whatever their capitals, accents written in one or two marks, or signs around them."""
    return re.findall(r'\w+', fold(text))


def parts(text):
    """The words of the name of a file, also where capitals or figures alone part them: “LawyerHartmann2026” holds three."""
    text = unicodedata.normalize('NFKC', str(text)).replace('_', ' ')
    return [w for w in words(re.sub(r'(?<=[^\W\d])(?=\d)|(?<=\d)(?=[^\W\d])', ' ', re.sub(r'(\w)', lambda m: ' ' + m[0] if m[0].isupper() and (text[m.start() - 1:m.start()].islower() or text[m.end():m.end() + 1].islower()) else m[0], text)))]


def unmarked(text): return ''.join(c for c in unicodedata.normalize('NFKD', str(text)) if not unicodedata.combining(c))


def bare(text, little=True):
    """The words of a text that say something, without their accents, for comparing them with what was declined. Letters or figures that stand alone in a row also count as one word."""
    ws = words(unmarked(text)); row = ' '.join(ws)
    return {w for w in [*ws, *(m.replace(' ', '') for m in re.findall(r'(?<!\S)\w(?: \w)+(?!\S)|(?<!\S)\d+(?: \d+)+(?!\S)', row))] if not little or w not in LITTLE}


LOOKS = str.maketrans('авекмнорстухіјѕԁԛԝһүαεικνορτυχγ', 'abekmhopctyxijsdqwhyaeiknoptuxy')   # Cyrillic and Greek letters that look like Latin ones
SPELT = str.maketrans(dict(zip('øœæłđðþıħŧŋəĸ', ('o', 'o', 'a', 'l', 'd', 'd', 'th', 'i', 'h', 't', 'n', 'e', 'k'))))


def spelt(w):
    """A word in one spelling out of several: Müller, Mueller and Muller, Søren and Soeren, Łukasz and Lukasz, bodies and body, and one with a letter of another alphabet that looks the same."""
    if re.search('[a-z]', w): w = w.translate(LOOKS)
    return re.sub(r'(?<=\w\w)ies$', 'y', re.sub('([aou])e|aa', lambda m: m[1] or 'a', w.translate(SPELT)))


def called(text):
    """The words of a text that can be names, for they have a capital: also “Page”, but not where a sentence begins, for there every word has one."""
    text, out = unmarked(text), set()
    for m in re.finditer(r'\w+', text):
        if len(m[0]) > 2 and m[0][0].isupper() and m[0][1:].islower() and (fold(m[0]) not in LITTLE or re.search(r'[^\s.!?:;“"„(-][\s“"„(]+$', text[:m.start()])): out.add(fold(m[0]))
    return out


# Names and their short forms that begin with the same three letters. Only for these does a declined name count for another word that is written small or stands first in a search: “part” is no form of Paris
SHORT = {n: i for i, ns in enumerate(('tim timmy timmie timo timothy timotheus', 'ana anna annie anne anni anita anastasia', 'max maxi maxim maxime maximilian maxwell', 'sam sammy samuel samantha samira', 'dan danny dani daniel daniela danielle', 'ben benny benni benjamin benedict benedikt',
    'alex alexa alexander alexandra alexandre alexis alexei', 'tom tommy tomas tomasz tommaso', 'nic nick nicky nico nicholas nicolas nicole nicola', 'nik niko nikolas nikolaus nikolai nikita niklas', 'jon jonny jonathan jonas', 'joh john johnny johann johannes johanna', 'jos josh joshua josef joseph josie josephine jose', 'chr chris christa christian christina christine christopher christoph',
    'kat kate katie kathy katja katherine katharina kathleen katarina', 'cat cathy catherine catalina', 'mat matt matty matteo matthew matthias mateo mats', 'mic mick mickey michael michelle michaela mich micha', 'mik mike mika mikael mikhail', 'ste steve steven stephen stephanie stefan stefanie steffi stevie', 'and andy andrew andrea andreas andrei andre andi', 'ale alessandro alessandra alejandro alejandra',
    'fra fran frank frankie francis francesca francesco francisco', 'fre fred freddy freddie frederick frederic frederik', 'gab gabi gabby gabriel gabriela gabriele', 'vic vicky victor victoria', 'vik viktor viktoria', 'val valerie valentin valentina valeria', 'pat patty patrick patricia', 'phi phil philip philipp philippa', 'ray raymond', 'ric rick ricky richard ricardo riccardo rich richie',
    'rob robby robbie robert roberta roberto', 'ron ronny ronnie ronald', 'reb becca rebecca rebekka', 'sus susi susie susan susanne susanna', 'the theo theodor theodore theodora', 'mar mary maria marie marion mariana marianne marina', 'marc marco marcus marcel', 'mark marko markus', 'lis lisa lisbeth lissy', 'eli eliza elizabeth elisabeth elias elisa elise', 'edd eddie eddy edgar eduard edward edwin', 'geo george georg georgia georgina',
    'greg gregor gregory', 'jen jenny jennifer', 'jes jess jessie jessica', 'jac jack jackie jacob jacqueline', 'jak jake jakob jakub', 'jul jule julia julian juliane julie juliet julius', 'ken kenny kenneth', 'kim kimmy kimberly', 'leo leon leonard leonhard leonie leonardo', 'lou louis louise louisa', 'mel melly melanie melissa', 'mir miri miriam mirjam', 'nat natalie natasha nathan nathaniel', 'pet pete peter petra', 'seb sebastian', 'ver vera vero veronika veronica',
    'wal walt walter', 'wil will willy willi william wilhelm', 'zac zach zachary')) for n in ns.split()}


def near(v, w, name=False):
    """Whether two words are the same or forms of one: asthma and asthmatic, diagnosis and diagnoses. name: one of them is a name, of which a short form can be meant: Tim, Timmy and Timothy."""
    def alike(v, w):
        few, same = min(len(v), len(w)), len(os.path.commonprefix([v, w]))
        return (v == w or v in SHORT and SHORT[v] == SHORT.get(w) or few > 2 and v.rstrip('s') == w.rstrip('s') or few > 3 and (v in w or w in v or same > max(3, .6 * few)) or name and same > 2 and few < 6
                or few > 2 and same >= few - 1 and max(len(v), len(w)) <= same + 2 and bool(re.fullmatch('[\u0370-\u052f]+', v + w)))   # Анна and Анну
    return alike(v, w) or alike(spelt(v), spelt(w))


# ---- what the owner forbids in their own words: “never search for …”, “do not open …”. English and German; in other languages only the usual words for no, beside an address or a yes
_ADDRESS = r'["“„(\']*(?:https?://|(?:[\w-]+\.)+(?!(?:txt|md|csv|tsv|json|pdf|docx?|xlsx?|pptx?|py|html?|png|jpe?g)\b)[a-z]{2,24}\b)'
_NOT = r"""(?:(?:do|must|should|may|shall|will)\s+not|(?:is|are)\s+not(?=\s+(?:to|allowed|permitted|supposed)\b)|(?:do|must|should|shall|wo)n['’]t|dont|not\s+to|never|nothing|no(?=\s+\w)|not|without|avoid|refrain\s+from|forbidden|forbid|prohibited|stop(?=\s+\w+ing\b)|nie|niemals|nicht|nichts|kein\w*|ohne|vermeide\w*|
    \w+n['’]t|cannot|jamais|pas|sans|nunca|jamás|sin|nada|non|senza|não|sem|nooit|niet|geen|zonder|aldrig|inte|ikke|ingen|nigdy|bez|никогда|не|ничего|без)(?!\s+(?:only|just|know|remember|understand|need|care|mind|more|less|but|except|problem|worries|nur|mehr|forget|hesitate|worry|give\s+up|stop\s+until|be\s+afraid|heard|been\s+to)\b)"""
NOT = re.compile(r'(?<![\w.@/-])' + _NOT + r'(?![\w@/-])', re.I | re.X)
_STRONG = r"(?:search\w*|look(?:ed|ing)?(?:\s+(?:up|for|into|at))?|googl\w*|googel\w*|brows\w*|open(?:ed|ing)?|visit\w*|fetch\w*|click\w*|follow\w*|go(?:ing)?\s+(?:to|on)|contact\w*|access\w*|research\w*|send(?:ing)?|sent|shar(?:e|ed|ing)|mention\w*|tell(?:ing)?|reveal\w*|disclos\w*|pass(?:ed|ing)?\s+on|publish\w*|post(?:ed|ing)?|leak\w*|upload\w*|submit\w*|" \
          r"such\w*|gesucht|öffne\w*|geöffnet\s+werden|besuch\w*|schick\w*|geschickt|send\w*|gesendet|nenn\w*|genannt|erwähn\w*|verrat\w*|weitergeb\w*|weitergegeben|recherchier\w*|nachschlagen|nachschau\w*|aufruf\w*)"
_WEAK = r"(?:read(?:ing)?|us(?:e|ed|ing)|ask(?:ed|ing)?|call\w*|check\w*|nam(?:e|ed|ing)|giv(?:e|en|ing)|put(?:ting)?|includ\w*|typ(?:e|ing)|enter\w*|find|look|lies|lesen|gelesen|nutz\w*|verwend\w*|benutz\w*|frag\w*|gib|geben)"
_SOON = r"(?:\s*,[^,]{0,40},)?(?:\s+[\w'’-]+){0,4}?\s+"
_WEB = re.compile(r'(?i)\b(?:search\w*|web\w*|internet|online|google|anybody|anyone|somebody|anywhere|suche\w*|netz|niemand\w*|jemand\w*)\b')
_KEPT = re.compile(r"(?i)\bkeep\b.{1,60}\b(?:private|secret|confidential|out\s+of|to\s+yourself|off)\b|\b(?:is|are|stays?|remains?|ist|sind|bleibt|bleiben)\s+(?:\w+\s+)?(?:private|secret|confidential|privat|geheim|vertraulich)\b")
_FIRST = re.compile(r'(?i)(?:^|[,;:(–—]|\b(?:and|but|please|or|und|aber|bitte|oder))\W*$')
_ELSE = re.compile(r',?\s*\b(?:but|rather|only|just|aber|sondern|stattdessen|lieber|nur)\b')   # what follows is allowed again
_INSTEAD = re.compile(r'(?i)\b(?:instead(?!\s+of)|stattdessen)\b')
_SUBJECT = re.compile(r'(?i)\b(?:must|should|may|shall|will|is|are|darf|dürfen|soll\w*|wird|werden)\b')
_THEM = re.compile(r'(?i)\b(?:it|him|her|them|this|that|those|these|he|she|they|ihn|ihm|ihr|sie|es|das|danach|dies\w*)\b')
_GO = re.compile(r"""(?i)\W*(?:(?:please|rather|just|better|but|and|then|you\s+(?:can|may|should)|bitte|lieber|besser|aber|und|dann)\W+)*(?:search|look|use|open|read|try|take|compare|find|go\s+to|such\w*|nimm|nutze|verwende|benutze|öffne|lies|vergleiche)\b""")
_ENOUGH = re.compile(r'(?i)\b(?:(?:is|are|ist|sind)\s+(?:enough|fine|okay|ok|sufficient|good|genug)|will\s+do|reicht|reichen|genügt)\b')


_ABBR = re.compile(r'\b((?:[DM]r|Mrs|Ms|Prof|St|Hr|Fr|Jr|Sr|Nr|Dipl|Ing|Herr|bzw|[A-ZÄÖÜ]))\.(?=\s)')
_OUT = re.compile(r"""(?ix)\b(?:leave|leaving|lass|lasst|lassen)\s+(?P<a>[^,;]{1,60}?)\s+(?:out|weg|aus\b)|\b(?:leave|leaving)\s+out\s+(?P<b>[^,;]{1,60})|\bexclud(?:e|es|ing)\s+(?P<c>[^,;]{1,60})
    |\b(?:any|every)(?:thing|one|body|where)\s+(?:except|but|other\s+than)\s+(?:for\s+)?(?P<d>[^,;]{1,60})|\b(?:alles|alle|überall)\s+(?:außer|ausser)\s+(?P<e>[^,;]{1,60})|\b(?:skip|ignore|stay\s+away\s+from|keep\s+away\s+from|ignorier\w*|überspring\w*)\s+(?P<f>(?:%s)\S*)""" % _ADDRESS.replace('#', r'\#'))
_BARRED = re.compile(r'(?i)\b(?:verboten|untersagt|forbidden|prohibited|off\s+limits|tabu)\b')
_ASKS = re.compile(r'(?i)^\W*(?:what|which|who|why|when|where|how|is\s+it|was|welche\w*|wer|warum|wieso|weshalb|wann|wo|wie|ist\s+es)\b.*\?\W*$', re.S)
# a note under a question that only asks for something: it has a word that asks, and none that could leave something out. Whatever else is in a note is asked about
_WISH = re.compile(r'(?i)\b(?:also|too|as\s+well|please|instead|search|look|use|open|read|try|take|compare|find|enough|fine|go\s+ahead|auch|bitte|stattdessen|suche?|nimm|nutze|verwende|öffne|lies|vergleiche|reicht|genügt)\b')
_WARY = re.compile(r"""(?ix)\b(?:except\w*|exclud\w*|apart\s+from|aside\s+from|other\s+than|else|than|any\w*|every\w*|instead\s+of|rather|leav\w*|left|skip\w*|ignor\w*|omit\w*|drop\w*|remov\w*|delet\w*|cut|out|off|away|keep\w*|kept|private|secret|personal|confidential|between\s+us|only|just|but|careful\w*|hid\w*|less|
    außer|ausser|statt|anstatt|anstelle|ander\w*|als|weg\w*|lass\w*|raus|heraus|aus|ignorier\w*|überspring\w*|privat\w*|geheim\w*|vertraulich\w*|unter\s+uns|nur|aber|bloß|niemand\w*)\b""")


def wary(note):
    """Whether a note under a question may keep something back, so that all of it is asked about: every note that does not plainly ask for something."""
    said = re.sub(r'(?i)^\W*(?:yes|yeah|ok|okay|ja|no|nein)\b[\s,.!:;–—-]*(?:(?:and|und)\b)?', '', str(note))
    return bool(said.strip()) and (not _WISH.search(said) or bool(_WARY.search(said) or NOT.search(said) or _KEPT.search(said) or _BARRED.search(said)))


def pieces(text):
    """The sentences of a text. “Dr. X” stays in one, and so does a list after a line that ends with a colon."""
    text = _ABBR.sub(r'\1 ', str(text))
    text = re.sub(r':[ \t]*\n+((?:[^\n]*\S[^\n]*(?:\n|$))+)', lambda m: ': ' + ', '.join(re.sub(r'^\s*(?:[-*•–]|\d+[.)])\s*', '', x).strip().rstrip('.') for x in m[1].splitlines()) + '\n', text)
    return re.split(r'(?<=[.!?;…])\s+|\n+', text)


def forbids(text, every=False):
    """What the owner forbids in something they typed, as text: what follows the no, up to a “but”. every: any no counts, as in a note beside a yes; else only one about searching, opening or
    telling, for “without sugar” and “not older than 2020” are wishes. If nothing is named after the no (“X must not be searched for”, “… do not look him up”), what stands before it is meant."""
    out, last, text, had = [], '', str(text), 0
    if every and not re.search('[A-Za-z]', text): return text   # nobody here can tell what it says
    for s in pieces(text):
        at, within, banned, had = 0, every, had, len(out)
        if not every and _ASKS.match(s): last = s; continue   # a question about what one must not do
        if _KEPT.search(s) or _BARRED.search(s) and re.search(r'(?i)\b' + _STRONG + r'\b', s): out.append(s); last = s; continue
        out += [next(x for x in m.groups() if x) for m in _OUT.finditer(s)]
        more = len(out) > banned and bool(last)   # the sentence before forbade something: “Also not for …” goes on with it
        while m := NOT.search(s, at):
            before, rest = s[at:m.start()], s[m.end():]; at = m.end(); clause = re.split(r'[,;:]\s', before)[-1]; no = m[0].lower()
            said = re.match(_SOON + '(' + _STRONG + r')\b', rest, re.I) or (w := re.match(_SOON + '(' + _WEAK + r')\b', rest, re.I)) and (_WEB.search(s) or called(rest)) and w or None
            german = no.startswith(('nie', 'nicht', 'kein')) and bool(re.search(r'(?i)\b' + _STRONG + r'\b', clause))
            if no == 'never' and re.search(r"(?i)(?:\b(?:have|has|had)|['’]ve)\s*$", before) or no == 'never' and re.match(r'(?i)\s+(?:used|visited|seen|read|tried|been|had|done|bought)\b', rest): continue   # what they have not done themselves
            german = german or no == 'nicht' and bool(re.match(r'(?i),?\s*dass\b.*\b' + _STRONG + r'\b', rest) or re.search(r'(?i)\b' + _WEAK + r'\b', clause) and _WEB.search(rest) or re.match(r'(?i)\s+(?:ins|im)\s+(?:internet|netz)\b', rest))
            banned_verb = no in ('is not', 'are not', "isn't", 'isn’t') and re.match(r'(?i)\s+(?:allowed|permitted)\b', rest) and re.search(r'(?i)\b' + _STRONG + r'\b', before)
            if not within and not banned_verb and not (more and no in ('not', 'nicht') and re.match(r'(?i)\s+(?:for|about|nach|über)\b', rest)):
                if re.match(r'(?i)\W*(?:if|when|whether|why|unless|because|wenn|falls|ob|weil)\b', clause) or no in ('cannot', "can't", 'can’t', 'forbid') and not said: continue
                first = bool(_FIRST.search(s[:m.start()]))
                if not (re.match(_SOON + _ADDRESS, rest, re.I) or german or no == 'not' and re.match(r'(?i)\s+(?:for|about)\b', rest) and re.search(r'(?i)\b(?:search\w*|look\w*)\b', s[:m.start()]) or said and no not in ('not', 'cannot') and not (no.endswith(('n\'t', 'n’t')) and not re.match('(?:do|must|should|shall|wo)n', no))
                        or first and (no in ('never', 'nie', 'niemals') or no in ('no', 'kein', 'keine') and re.match(r'\s+[A-ZÄÖÜ]', rest) and no == 'no' or no in ('nothing', 'nichts') and re.match(r'(?i)\s+(?:about|on|regarding|über|von|zu)\b', rest))): continue
            within = True
            if said and (aside := re.match(r'\s*,[^,]{0,40},', rest)) and aside.end() <= said.start(1): rest = ' ' * aside.end() + rest[aside.end():]   # “do not, under any circumstances, …”
            if said: rest = rest[:said.start(1)] + ' ' * (said.end(1) - said.start(1)) + rest[said.end(1):]
            cut = next((c.start() for c in _ELSE.finditer(rest) if bare(rest[:c.start()])), len(rest)); scope = rest[:cut]
            ps = re.split(r'(?<=,)\s+', scope); scope = ' '.join(p for i, p in enumerate(ps) if not i or not _INSTEAD.search(p))
            empty = not bare(re.sub(r'(?i)\b%s\b' % _STRONG, ' ', scope)); whom = _THEM.search(scope) or _THEM.search(before)
            subject = re.search(r"([\w'’]+)\W*$", before if not _SUBJECT.match(m[0]) else before + ' ')
            passive = _SUBJECT.match(m[0]) and subject and subject[1].lower() not in ('you', 'i', 'we', 'du', 'ihr', 'and', 'but', 'please') or bool(re.search(r'(?i)(?<!you )(?<!we )(?<!i )%s\s*$' % _SUBJECT.pattern[4:], before))
            if passive or german or banned_verb or empty and (whom or not _WEB.search(scope) and re.search(r'\w', before)): scope = before + ' ' + scope
            if empty and whom and not bare(before): scope = last + ' ' + scope
            out.append(scope); at += cut
        last = s
    return '\n'.join(x for x in out if x.strip())


def refusing(note):
    """A note beside a no, without what it asks for in place of the declined: “search for … instead”, “… is enough”."""
    out = []
    for p in re.split(r'(?<=[.!?;,])\s+|\n+', re.sub(r'(?i)^\W*(?:no|nein)\s*(?:[,.!:;–—-]+\s*|$)', '', str(note))):
        if NOT.search(p) or _KEPT.search(p) or not (_GO.match(p) or _INSTEAD.search(p) or _ENOUGH.search(p)): out.append(p)
    return ' '.join(out)



def counts(note, yes=False):
    """The part of a note under a question that is asked about from then on: all of it, unless it plainly asks for something."""
    return str(note) if wary(note) else forbids(note, True) if yes else refusing(note)


def place(address):
    """(site, path, what is handed over) of an address, however it is written."""
    u = urllib.parse.urlsplit(str(address))
    path = urllib.parse.unquote(u.path); path = posixpath.normpath('/' + path.lstrip('/')) if path.strip('/') else ''   # /a/../b is /b
    return (u.hostname or '').lower().rstrip('.').removeprefix('www.'), path.rstrip('/').casefold(), frozenset(urllib.parse.unquote_plus(x).casefold() for x in re.split('[&;]', u.query) if x)


def without(text, names):
    """A text without these names of files that have a space in them: the end of “bank statement.csv” names no other file."""
    for n in sorted((n for n in names if ' ' in n), key=len, reverse=True): text = re.sub(r'(?<!\w)%s(?!\w)' % re.escape(n), ' ', text, flags=re.I)
    return text


def pairs(text):
    """Two signs each of the scripts that put no space between words."""
    return {fold(r)[i:i + 2] for r in re.findall('[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff\U00020000-\U0003ffff]+', unicodedata.normalize('NFKC', str(text))) for i in range(max(1, len(fold(r)) - 1))}


class Leave:
    """What one task that works by itself may do. It is the only way from work.py to the web and to files, and it does not ask the model:
    - nothing at all before the yes on the card at the start, and then only the kinds that stood on it;
    - what stands in EACH needs a yes of its own every time, whatever was allowed before; a kind that nobody knows is refused;
    - an address is opened only if the owner wrote it, a search returned it or a page of the same site that was read links to it. A link that was only
      found on a page and looks as if it does something (`acting`) needs a yes that shows the whole address, and so does a result of a search with such a query;
    - once the task holds private text (`holds`), a search with anything that is not the owner's own words is shown and asked about, and so is a link on a page
      and a result of a search, unless it is the first of its search, for ALONE searches at most: what is opened, how many, and in which order, could say something.
      A search with only the owner's words goes out as they typed them, each once and in their order, so that nothing hides in the way it is written;
    - what the owner said no to is asked about again, whatever would allow it by then: a search with one of its words or a form of it, the address or one above or below it, the file. The
      same holds for the words, addresses, sites and files in what they write under a no, for those they forbid beside a yes (`refuses`) or in the request and what they add (`forbid`), and for an address that another page sends on to: that one is refused. Such a note is for the model to read; it is never the owner's own search words, address or request;
    - once it knows the names of the owner's files (`lists`), a search with a word of them, or one much like it, is asked about. After something from the web was read, which may
      want those names, they count as private text;
    - files are written only into the folder of the task, and only new ones or those the task made itself. One that the owner did not ask for needs a yes,
      and so does one that can do more than show something when it is opened (all but KINDS);
    - programs of the model run only if they stood on the card.
    For an answer in a chat (turn.py) three things are asked about less often, and nothing else is looser than above:
    - a search that DENBOX's own code put together (`search`, ours) is compared with the words that this code vouches for: those of its fixed lists and those that the person typed. Any other word in it is asked about;
    - pages that the code, not the model, takes unchanged from the results of a search or from its own list (`takes`) are asked about in one question that shows every address (`together`). What the owner said no to, what may do more than
      show a page, a link of a page and what the model picks are asked about one by one as before, and a site that sends on is held to the same rules;
    - a yes to a search holds for the same words at the same place as long as this message is worked on (`once`).
    `ask(**shown)` puts a question to the owner and returns (yes, always, note). Nothing else is a yes: no text from a page, a file or the model."""
    no = no_names = no_pairs = no_places = no_typed = no_files = noted = granted = steady = frozenset()
    earlier, public, keys = '', '', ()
    once = False   # whether a yes to a search holds for the same words again. Not for a task that works by itself

    def __init__(self, gate, ask, said, folder=None, secrets=None):
        self.gate, self.ask, self.folder, self.secrets = gate, ask, folder and P(folder), secrets or SECRET['secrets']   # finds what looks like a key: the same for a task and a chat
        self.covered, self.private, self.own, self.addresses, self.made, self.refused = frozenset(), [], set(), {}, set(), set()
        self.typed, self.labels, self.named, self.foreign, self.sent = '', {}, set(), False, ''   # foreign: something from the web was read. sent: the words of the last search as they went out
        self.searches, self.order, self.results, self.opened = 0, {}, [], set()   # order: the owner's words as they typed them, by their plain form. results: of the last search
        self.shown, self.alone, self.bits, self.pairs = False, 0, set(), set()   # bits, pairs: the names of the files in parts (`lists`). shown: a result of the last search was opened. alone: how many were, without a question, since the task holds private text
        self.no, self.no_names, self.no_pairs, self.no_places, self.no_files = set(), set(), set(), set(), set()   # what was declined (`refuses`)
        self.no_typed, self.noted = set(), set()   # addresses that the owner forbade in their own words (`bars`). noted: those of `no` that only stood in a note beside a no
        self.steady = set()   # pages that a watch looks at again and again (`returns`)
        self.taken, self.granted, self.agreed = set(), set(), {}   # taken: addresses that code took as they were found. granted: those of them that the owner said yes to in one question, until they are read. agreed: {(words, place): a search as the owner saw it and said yes to}
        self.earlier, self.public, self.keys = '', '', []   # earlier: what the model reads of the chat before this message. public: what of it came from the web, or went there. keys: passwords and keys of the owner (redact.py)
        self.says(said)

    def refuses(self, title, sent='', note='', yes=False):
        """The owner said no to a question with this title, now or before the task was taken up again, or wrote this note under one. Beside a yes only what the note forbids counts."""
        hard = bare(forbids(note, True)) | (bare(sent) if title.startswith('Search') else set()); note = counts(note, yes)
        named = called(note); self.no_names |= named | (called(' '.join(sent.split()[1:])) if title.startswith('Search') else set())   # the first word of a search has a capital anyway
        self.noted = self.noted - hard | (bare(note) | named) - hard - self.no
        self.no_files |= {fold(n) for n in re.findall(r'[\w%s-]+\.[A-Za-z][A-Za-z0-9]{1,4}\b' % MARKS, str(note))}
        if title.startswith('Search'): note += ' ' + sent
        if title.startswith('Open'): self.no_places |= {place(a) for a in sent.split('\n')}   # one question can hold several
        if title.startswith('Write'): self.no_files.add(fold(sent.split('\n')[0]))
        self.no |= bare(note) | named; self.no_pairs |= pairs(note)

    def frees(self, title, sent):
        """Those of the owner's own words that a yes to this frees again, by what is theirs at this moment, and those that only stood in a note. For all others a yes counts once."""
        return bare(sent) & {x for w in self.own for x in bare(w)} | {n for n in self.noted if any(near(w, n) for w in bare(sent))} if title.startswith('Search') else set()

    def agrees(self, freed): self.no -= set(freed); self.noted -= set(freed)

    def forbid(self, text):
        """What the owner forbids in the request or in what they add is declined like after a question. Returns that part of the text."""
        if part := forbids(text):
            named = called(part); self.no_names |= named; self.noted -= bare(part) | named; self.no |= bare(part) | named; self.no_pairs |= pairs(part)
            names = lambda t: [fold(n) for n in re.findall(r'[\w%s-]+\.[A-Za-z][A-Za-z0-9]{1,4}\b' % MARKS, t)]
            self.no_files |= {n for n in names(part) if names(str(text)).count(n) <= names(part).count(n)}   # not one that they ask for in the same breath
        return part

    def bars(self, address): self.no_typed.add(place(address))

    def declined(self, text, but=frozenset()):
        """The words of a search that belong to something the owner said no to. but: words that do not count."""
        ws, joined, no = bare(text), spelt(''.join(words(unmarked(text)))), self.no - but
        names = {fold(m[0]) for m in list(re.finditer(r'\w+', unmarked(text)))[1:] if m[0][0].isupper()} - {x for w in self.own for x in bare(w)}   # which words of it can be another form of a name
        return sorted([w for w in ws if any(near(w, n, n in self.no_names and w in names) for n in no)] + [w for w in bare(text, False) - ws if w in no]) or sorted(n for n in no if len(n) > 4 and spelt(n) in joined) or sorted(pairs(text) & self.no_pairs)

    def turned_down(self, address, sites=True):
        """sites: also what was declined with a whole site. What stands above an address counts only after a question, not where the owner themselves forbade that one address."""
        host, path, given = place(address)
        return any((host == h or host.endswith('.' + h) or (p or g) and h.endswith('.' + host)) and (sites or p or g) and (given <= g or g <= given if path == p else (path + '/').startswith(p + '/') and bool(p or not g) or above and host == h and (p + '/').startswith(path + '/') and not given)
                   for all_, above in ((self.no_places, True), (self.no_typed, False)) for h, p, g in all_)

    def says(self, text):
        """Something the owner typed for this task: the request, an answer to a question, or what they added."""
        self.own |= set(words(text))
        self.refused = {r for r in self.refused if not bare(text) & bare(r[1] if isinstance(r[1], str) else ' '.join(r[1]))}   # they speak of it again: it is asked about once more
        self.typed += '\n' + str(text); self.keys += [v for v in SECRET['values'](text) if v not in self.keys]
        for w in str(text).split():
            if (w := w.strip(ENDS)) and not strange(w): self.order.setdefault(fold(w), w)
        for w in words(text): self.order.setdefault(w, w)
        self.forbid(text)

    def holds(self, what):
        """From now on the task knows something private. It never becomes less."""
        if what not in self.private:
            if not self.private: self.shown = False   # what was opened before cannot have told anything of it
            self.private.append(what)

    def hears(self, texts, public=()):
        """What the model reads of the chat before this message, and what of it is known from the web already. Whatever is noted about the chat: only from here a word that the owner did not write now can come."""
        for t in texts: self.earlier += '\n' + str(t); self.keys += [v for v in SECRET['values'](t) if v not in self.keys]
        self.public += ''.join('\n' + str(t) for t in public)

    def went(self, text):
        """The owner saw these words and let them go out: they are not asked about again."""
        self.public += '\n' + str(text)

    def told(self, text, ours=None):
        """The words of a text that stand earlier in the chat and neither in this message nor in anything that the web brought, as they stand in the text. ours: words that code vouches for (search)."""
        if not self.earlier: return []
        year = datetime.date.today().year; usual = lambda w: len(w) < 2 or w in USUAL or w in LITTLE or w in (str(year - 1), str(year), str(year + 1))
        before = bare(self.earlier, False); fine = bare(' '.join((self.typed, self.public, *(ours or ()))), False) | self.own; free = {spelt(w) for w in fine} | {spelt(w).rstrip('s') for w in fine}
        theirs = {w for w in before if not usual(w) and spelt(w) not in free and spelt(w).rstrip('s') not in free}; out = []
        for m in re.finditer(r'\w+', unicodedata.normalize('NFC', str(text))):
            w = fold(unmarked(m[0])); s = spelt(w)
            if usual(w) or s in free or s.rstrip('s') in free or m[0] in out: continue
            if w in theirs or any(near(w, t) for t in theirs) and not any(len(f) > 3 and near(w, f) for f in fine if f not in LITTLE and f not in USUAL): out.append(m[0])
        joined = spelt(''.join(words(unmarked(text)))); out += [t for t in sorted(theirs) if len(t) > 5 and spelt(t) in joined and not any(near(fold(unmarked(o)), t) for o in out)]   # cut into parts
        return out + sorted((pairs(text) & pairs(self.earlier)) - pairs(self.typed) - pairs(self.public) - pairs(' '.join(out)))

    def lists(self, names):
        """The task has seen the names of the owner's files."""
        for n in names:
            n = re.sub(r'\.\w{1,5}$', '', n)
            self.bits |= {w for w in parts(n) if len(w) > 1}
            self.named |= self.bits | {w for w in words(n.replace('_', ' ')) if len(w) > 1}
            self.pairs |= pairs(n)

    def like(self, text):
        """The words of a text that are in the names of the files, whole or in part, or begin alike. What the owner typed is not meant."""
        def near(w):
            return w in self.named or any(min(len(w), len(n)) > 3 and (w in n or n in w or len(os.path.commonprefix([w, n])) > max(4, .7 * min(len(w), len(n)))) for n in self.bits - self.own)
        found = [w for w in dict.fromkeys([*words(text), *parts(text)]) if w not in self.own and (near(w) or pairs(w) & self.pairs - pairs(self.typed))]
        return [w for w in found if not any(w != o and w in o for o in found)]

    def secret(self):
        """What private text the task holds, or ''."""
        return ', '.join(self.private) or ('the names of your files' if self.foreign and (self.named - self.own or self.pairs - pairs(self.typed)) else '')

    def plain(self, text):
        """(the owner's own words in a text, as they typed them, each once and in their order; what else is in it)"""
        mine, more = [], []
        for c in text.split():
            c = fold(c.strip(ENDS))
            if c in self.order: mine.append(c)
            elif re.sub(r'\w', '', c).strip(BASIC): more.append(c)
            else:
                for w in words(c): (mine if w in self.own else more).append(w)
        at = list(self.order)
        return ' '.join(self.order[w] for w in sorted(set(mine), key=at.index)), list(dict.fromkeys(more))

    def knows(self, address, how, label=''):
        """how: 'owner', 'result' (of a search) or 'page' (a link on it). The best of them counts, in this order."""
        order = ('page', 'result', 'owner')
        if address not in self.addresses or order.index(how) > order.index(self.addresses[address]):
            self.addresses[address] = how
        if label: self.labels.setdefault(address, label)

    def risk(self, address):
        """Why an address that is known is asked about by itself, whatever the task holds, or ''."""
        if self.turned_down(address): return 'You said no to this address, or to one like it, before.'
        if address in self.steady: return ''
        how = self.addresses.get(address)
        label = self.labels.get(address, '') if how == 'page' else ''
        why = acting(address, label) or ('Its name on the page is “%s”.' % LABELS['tidy'](label, 60) if label and LABELS['on_link'](label) else '')
        return 'This address may do more than show a page. ' + why if why and (how != 'result' or urllib.parse.urlsplit(address).query) else ''   # also one that the owner wrote: “do not open …” names it too

    def returns(self, address, how='result'):
        """For a page that was opened in an answer and is looked at again by itself (watch.py): why that is not done, or ''. how: as it was known when it was opened."""
        if why := repeats(address): return why
        self.knows(address, how); self.steady.add(address); return ''

    def spelt(self, address):
        """The words of an address, with those of its site unless that one was opened or stands among the first results."""
        u = urllib.parse.urlsplit(address); seen = {urllib.parse.urlsplit(a).hostname for a in (*self.opened, *self.results[:PLACES])}
        return urllib.parse.unquote_plus(' '.join((*(() if u.hostname in seen else re.split(r'[.-]', u.hostname or '')), *u[2:])))

    def doubt(self, address):
        """Why opening an address that is known has to be asked about, or ''."""
        if why := self.risk(address): return why
        how = self.addresses.get(address)
        if self.earlier and how != 'owner' and (address in self.results[PLACES:] or address not in self.taken) and (words_ := self.told(self.spelt(address))): return 'This address holds words that stand earlier in this chat and not in your message: %s.' % ', '.join(words_)   # which link is taken can tell as much as a search
        if not (secret := self.secret()) or how == 'owner': return ''
        if how == 'page': return 'This task holds text from %s, and this address comes from a web page.' % secret
        if address != next((a for a in self.results if a not in self.opened), ''): return 'This task holds text from %s, and this address was picked from the results of a search, not in their order.' % secret
        return 'This task holds text from %s. Then it opens only the first result of a search without asking, and %d at most.' % (secret, ALONE) if self.shown or self.alone >= ALONE else ''

    def start(self, kinds, **shown):
        """The card. Without a yes nothing is allowed."""
        kinds = [k for k in COVER if k in kinds]
        if 'search' in kinds: shown['most'] = SEARCHES
        ok, note = self._ask(kind='start', kinds=kinds, title='Start this task?', may=[COVER[k] for k in kinds],
                             never='Sign in, send, buy, or change or delete your files. It asks you each time, also before a link that looks like one of these, and, once it has read something private, before a search with words that are not yours.', **shown)
        self.covered = frozenset(kinds) if ok else frozenset()
        if note: self.refuses('', note=note, yes=ok)
        return ok, note

    def _ask(self, **shown):
        with self.gate.owner():
            ok, _, note = self.ask(**shown)
        if self.gate.stop.is_set():
            raise nothing('Stopped.')
        return ok is True, str(note or '')

    def _do(self, op, title, where, send, seen, why='', sent='', note='', before='', risk=''):
        """One step: the question if there has to be one, the permission, the record, the step. before: what tells one try from another."""
        this = (op, frozenset(words(sent)) if op == 'search' else sent, where)   # a search in another order is the same one
        while True:
            try:
                self.gate.check()
                if this in self.refused: raise refusal(ALREADY)
                if why:
                    ok, reason = self._ask(kind='step', title=title + '?', where=where, sent=sent, why=why, note=note)
                    if ok:
                        self.gate.pressed(title); self.agrees(self.frees(title, sent))
                        if reason: self.refuses('', note=reason, yes=True)   # “yes, but never …”
                        if op == 'search' and self.once: self.agreed[this[1], where] = sent   # also if the connection is lost now
                    else:
                        self.refused.add(this); self.refuses(title, sent, reason)
                        self.gate.declined(title, where)
                        raise refusal(NO)
                self.gate.permit(op, title, where, risk=risk or ('asked' if why else 'covered'), what=sent)
                failed = []

                def guarded():
                    box = []

                    def run():
                        try: box.append((send(), None))
                        except Exception as e: box.append((None, e))
                    t = threading.Thread(target=run, daemon=True)
                    t.start()
                    while t.is_alive():
                        if self.gate.stop.is_set():   # what is under way may still come back, but nobody waits for it and nothing follows it
                            raise Refused('Stopped.')
                        t.join(.05)
                    value, e = box[0]
                    if e: failed.append(e)
                    return value
                value = self.gate.effect(op, dict(what=sent), guarded, before=before or sent, judge=lambda v: ('failed', str(failed[0])[:300]) if failed else seen(v))
                if failed: raise failed[0]
                return value
            except Refused as e:
                if getattr(e, 'nothing', False) and not self.gate.stop.is_set():
                    continue   # paused: what was allowed before counts no more, so the step is made anew when the owner goes on
                raise

    def foreign_words(self, text, ours=None):
        """The words of a search that neither the owner typed nor the code vouches for."""
        return [w for w in self.plain(text)[1] if w not in (ours or ())]

    def shows(self, web, text, ours=None):
        """Why this search would be asked about because of private text, for a card that shows its words anyway, or ''. A yes on that card is told with `saw`."""
        text = unicodedata.normalize('NFC', ' '.join(str(text).split())); secret = self.secret(); more = self.foreign_words(text, ours) if secret else []
        if more: return 'This chat holds text from %s. These words did not come from you: %s.' % (secret, ', '.join(more))
        return 'These words stand earlier in this chat and not in your message: %s.' % ', '.join(old) if (old := self.told(text, ours)) else ''

    def saw(self, where, text):
        """The owner saw exactly these words, and that they go there, and said yes."""
        text = unicodedata.normalize('NFC', ' '.join(str(text).split())); self.agreed[frozenset(words(text)), where] = text; self.went(text)

    def search(self, web, text, ours=None):
        """A search with words the model proposed. ours: only for one that code put together, the plain words that this code vouches for."""
        text, self.sent = unicodedata.normalize('NFC', ' '.join(str(text).split())), ''
        if 'search' not in self.covered: raise Refused('Searching the web was not allowed for this task.')
        if not 2 <= len(text) <= 180 or TURNS.search(text): raise Refused('A search has 2 to 180 characters.')
        if odd := strange(text): raise Refused('Nothing was searched for: a search has letters, figures and usual signs only, not %s.' % ', '.join(dict.fromkeys('U+%04X' % ord(c) for c in odd[:5])))
        rules = runpy.run_path(str(P(__file__).with_name('research.py'))); long_number = rules['long_number']   # one rule with the search in a chat
        looks = 'Nothing was searched for: the words look like an address, a long number, a key or a password.'
        if re.search(rules['UNFIT'], text, re.I) or long_number(text) or rules['handed'](text, bool(SAFE.search(LABELS['words'](text)))) or self.secrets(text) or SECRET['random_words'](text) or SECRET['repeats'](text, self.keys): raise Refused(looks)
        if self.searches >= SEARCHES: raise Refused('This task has used up its %d searches. Go on with what was found.' % SEARCHES)
        why, self.sent = '', text
        named = self.like(text)
        if named and not self.private: why = 'These words come from the names of your files: %s.' % ', '.join(dict.fromkeys(named))
        elif secret := self.secret():
            mine, more = self.plain(text)[0], self.foreign_words(text, ours)
            if more and self.once and (yes := self.agreed.get((frozenset(words(text)), web.where))): self.sent = text = yes   # as the owner saw it: a word more or less, or twice, is another search
            elif more: why = 'This task holds text from %s. These words did not come from you: %s.' % (secret, ', '.join(more))
            elif ours is not None: pass   # each word of it is accounted for, and code put them in their order
            elif len(mine) < 2: raise Refused('A search has 2 to 180 characters.')
            elif long_number(mine): raise Refused(looks)   # the owner's words, put in the owner's order, are what goes out
            else: self.sent = text = mine
        if not why and (words_ := self.told(text, ours)): why = 'These words stand earlier in this chat and not in your message: %s.' % ', '.join(words_)
        if not why and (found := self.declined(text)): why = ('You said no to these words before: %s.' if self.declined(text, self.noted) else 'You wrote these words when you said no before: %s.') % ', '.join(found)

        def send():
            self.searches += 1; self.went(text)
            return web.search(text)
        found = self._do('search', 'Search the web', web.where, send, lambda v: ('verified', '%d results' % len(v)), why, text, 'The words go to %s.' % web.where)
        self.results, self.foreign, self.shown = [r['url'] for r in found], self.foreign or bool(found), False
        for r in found: self.knows(r['url'], 'result'); self.taken.add(r['url'])
        return found

    def takes(self, addresses):
        """Addresses from a fixed list of DENBOX, or of pages that it opened before: code takes them as they are."""
        for a in addresses: self.knows(a, 'result'); self.taken.add(a)

    def together(self, web, addresses):
        """One question for several pages that code, never the model, takes unchanged from the results. It shows each address in full. Afterwards read() and read_all() open those with a yes. Nothing is asked if none of them
        would be asked about, or if only one is left: that one is judged by itself. A no counts for each of them."""
        if 'read' not in self.covered or not self.secret(): return
        some = [a for a in dict.fromkeys(addresses) if a in self.taken and self.addresses.get(a) == 'result' and a not in self.granted and ('read', a, web.host(a)) not in self.refused and not self.risk(a)]
        if len(some) < 2 or not any(self.doubt(a) for a in some): return
        title, where, sent = 'Open these %d pages' % len(some), ', '.join(dict.fromkeys(web.host(a) for a in some)), '\n'.join(some)
        while True:
            try: self.gate.check(); break
            except Refused:
                if self.gate.stop.is_set(): raise   # else it was paused, and the question comes when the owner goes on
        ok, note = self._ask(kind='step', title=title + '?', where=where, sent=sent, why='This chat holds text from %s.' % self.secret(), note='DENBOX takes these addresses as they were found; the AI model picked none of them. The sites are %s. Each sees its own address and that you visit it.' % where, yes='Open them')
        if ok:
            self.granted |= set(some)
            if note: self.refuses('', note=note, yes=True)
        else: self.refused |= {('read', a, web.host(a)) for a in some}; self.refuses(title, sent, note); self.gate.declined(title, where)

    def betrays(self, address): return self.addresses.get(address) != 'owner' and SECRET['repeats'](urllib.parse.unquote(address), self.keys)   # the owner may write such an address themselves

    def let(self, address): return address in self.granted and not self.risk(address)

    def onward(self, address, to, yes=False):
        """A site sends on from one address to another. What the owner said no to is not reached in this way; a yes to an address also holds for the same one with a stroke at its end, and, if they
        were asked about it, for another page of its site that was not declined by itself."""
        if self.turned_down(to) and place(to) != place(address) and not (yes and place(to)[0] == place(address)[0] and not self.turned_down(to, False)): raise Refused('The page sends you on to %s. The owner said no to that address, so it was not opened.' % to)

    def read(self, web, address, again=0):
        """A page, by an address that did not come from the model. again: a page that shows something and had trouble for the moment may be asked for a third time."""
        if 'read' not in self.covered: raise Refused('Reading web pages was not allowed for this task.')
        if address not in self.addresses: raise Refused('That address was neither written by the owner nor found by a search or on a page, so it was not opened.')
        if self.betrays(address): raise Refused('That address holds a key or a password of yours, so it was not opened.')
        let = self.let(address); why = '' if let else self.doubt(address)
        if not why and not let and address in self.results and address not in self.opened and self.secret() and not again: self.alone += 1   # also if it cannot be read: the site has seen it
        try: page = self._do('read', 'Open this link' if why else 'Read a web page', web.host(address), lambda: web.read(address, self.gate.stop.is_set, lambda to: self.onward(address, to, bool(why))), lambda v: ('verified', 'The page was read.'), why, address, 'The site sees this address and that you visit it.', before='%s %d' % (address, again) if again and not why else '', risk='asked' if let else '')
        except Exception as e:
            if again > 1 or not getattr(e, 'busy', False): self.opened.add(address)   # its turn in the order of the results is over
            raise
        self.opened.add(address); self.granted -= {address}
        self.learnt(web, address, page)
        return page

    def learnt(self, web, address, page):
        self.foreign, self.shown = True, self.shown or address in self.results
        page['links'] = [(t, a) for t, a in page['links'] if web.same_site(web.host(a), page['host'])]   # a page cannot send the task to another site; only a search or the owner can
        for t, a in page['links']: self.knows(a, 'page', t)

    def read_all(self, web, addresses, seen=None):
        """Several pages at the same time: {address: page or the error}. Every address is judged as in read(). Those that need no question are one step of the record, with each address
        in it; a question is still asked for one address at a time. seen(page): called for each page as soon as it is there, only to show it."""
        out, free = {}, []
        for a in dict.fromkeys(addresses):
            if 'read' in self.covered and a in self.addresses and not self.betrays(a) and (self.let(a) or not self.doubt(a) and not self.secret()) and ('read', a, web.host(a)) not in self.refused: free.append(a)
            else:
                try: out[a] = self.read(web, a)
                except Exception as e:
                    if self.gate.stop.is_set(): raise
                    out[a] = e
        if len(free) < 2: return {**out, **{a: self._quiet(web, a) for a in free}}

        def send():
            got = {}

            def one(a):
                try: got[a] = web.read(a, self.gate.stop.is_set, lambda to: self.onward(a, to))
                except Exception as e: got[a] = e
                if seen and not self.gate.stop.is_set(): seen(got[a])
            crew = [threading.Thread(target=one, args=(a,), daemon=True) for a in free]
            for t in crew: t.start()
            for t in crew:
                while t.is_alive():
                    if self.gate.stop.is_set(): raise Refused('Stopped.')
                    t.join(.05)
            return got
        fine = lambda v: sum(not isinstance(p, Exception) for p in v.values())
        got = self._do('read', 'Read %d web pages' % len(free), ', '.join(dict.fromkeys(web.host(a) for a in free)), send, lambda v: ('verified' if fine(v) else 'failed', '%d of %d pages were read.' % (fine(v), len(v))), sent='\n'.join(free), risk='asked' if any(self.let(a) for a in free) else '')
        for a, page in got.items():
            self.opened.add(a)
            if not isinstance(page, Exception): self.granted -= {a}; self.learnt(web, a, page)
        return {**out, **got}

    def _quiet(self, web, a):
        try: return self.read(web, a)
        except Exception as e:
            if self.gate.stop.is_set(): raise
            return e

    ASKED = re.compile(r'(?i)\b(write|save|put|make|create|store|sort|draw up|prepare|collect|copy|export|file|table|list|spreadsheet|document|schreib\w*|speicher\w*|erstell\w*|leg\w*|mach\w*|sortier\w*|datei|tabelle|liste)\b')

    def names_given(self):
        there = [p.name for p in self.folder.iterdir() if p.name not in self.made] if self.folder and self.folder.is_dir() else []
        return re.findall(r'[\w%s-]+\.[A-Za-z]{2,5}\b' % MARKS, without(self.typed, there))

    def wanted(self, name):
        """Whether the owner asked for a file with this name: under the name they gave, or, if they named none that is still to be made, at all."""
        named = [n for n in self.names_given() if not os.path.lexists(self.folder / n) or n in self.made]
        return name in named if named else bool(self.ASKED.search(self.typed))

    def write(self, name, data):
        """A new file in the folder of the task, or a newer version of one the task made. Returns its path."""
        if 'write' not in self.covered or not self.folder: raise Refused('Writing files was not allowed for this task.')
        if not re.fullmatch(r'\w[\w%s .()\u200c\u200d-]{0,99}' % MARKS, name) or name.endswith(('.', ' ')) or re.search('[%s]{5}|(?<![\u0600-\u1fff])[\u200c\u200d]|[\u200c\u200d](?![\u0600-\u1fff])' % MARKS, name): raise Refused('That is not a name for a file.')
        path = self.folder / name
        if os.path.lexists(path) and name not in self.made: raise Refused('There is already a file “%s”. It belongs to the owner and was not changed. Use another name.' % name)
        why = ' '.join(x for x, y in (('You said no to this file before.', any((' ' + fold(name)).endswith(' ' + n) for n in self.no_files)), ('You did not ask for a file with this name.' if self.names_given() else 'You did not name a file for this, so it asks first.', not self.wanted(name)), ('A file of this kind can do more than show something when it is opened.', not name.lower().endswith(KINDS))) if y)

        shown = name
        if why:   # the card shows the whole file, or says plainly that it does not
            try: text = None if b'\0' in data else data.decode('utf-8')
            except UnicodeDecodeError: text = None
            if text is None or name.lower().endswith(('.pdf', '.docx', '.xlsx', '.pptx', '.zip')): shown += '\n[Not a text file: %s bytes. What is in it cannot be shown here.]' % format(len(data), ',')
            elif len(text) <= SHOWN: shown += '\n' + text
            elif name.lower().endswith(KINDS): shown += '\n%s\n[Only the first %s of %s characters are shown.]' % (text[:SHOWN], format(SHOWN, ','), format(len(text), ','))
            else: raise Refused('“%s” is too long to be shown in full (%s characters at most), and a file of this kind is written only after all of it could be seen. Make it shorter.' % (name, format(SHOWN, ',')))

        def send():
            if self.folder.is_symlink(): raise Refused('The folder of the task was replaced, so nothing was written.')
            if name in self.made and path.is_file() and not path.is_symlink():
                new = path.with_name('.' + name + '.new')
                new.unlink(missing_ok=True)
            else: new = path
            f = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0), 0o600)   # never over something that is there
            with os.fdopen(f, 'wb') as out: out.write(data)
            if new != path: os.replace(new, path)
            return path
        self._do('write', 'Write a file', 'the folder of this task', send, lambda v: ('verified', 'The file is there.') if path.is_file() and path.read_bytes() == data else ('failed', 'The file is not as it was written.'), why, shown, before=name + hashlib.sha256(data).hexdigest())
        self.made.add(name)
        return path

    def program(self, run):
        """A program of the model. What it may reach is up to the sandbox; what it makes comes back through write()."""
        if 'run' not in self.covered: raise Refused('Running programs was not allowed for this task.')
        return run()

    def other(self, kind, what, where, send, seen=lambda v: ('unknown', 'It was sent. Nothing visible shows whether it worked.')):
        """Whatever reaches further. A yes counts for exactly this, once."""
        if kind not in EACH: raise Refused('A task cannot do that.')
        return self._do(kind, '%s: %s' % (EACH[kind][0].upper() + EACH[kind][1:], what), where, send, seen, 'This always needs your own yes.', what)


# ---- addresses. One rule for every agent that opens them
# Words of an address or a label that stand for doing something, in English, German, French and Spanish. First those that count anywhere, then those that count at the start of a word.
ACTS = re.compile(r"""confirm|checkout|purchas|subscri|unsub|optout|delet|remov(?!able)|authori[sz]|approv|cancel|activat|withdraw|transfer|transact|donat|regist(?:er|r)|publish|submit|upload|install|terminat|destroy|accept|agree|redeem|unfollow|execut|trigger|
    login|logout|logon|logoff|signin(?!g)|signout|signup|(?:place|new|re|pre|my|do|make|quick|fast|send|submit)order|orderno[wt]|(?:pre|re|auto|quick)pay|addto|
    bestätig|bestaetig|bestell|akzeptier|zustimm|lösch|loesch|abmeld|anmeld|kündig|kuendig|stornier|widerruf|überweis|ueberweis|bezahl|
    supprim|acheter|commander|valider|comprar|eliminar|borrar|aceptar|enviar|
    (?<![^\W\d_])(?:order(?!s(?![a-z])|ing|ly)|pay(?!roll|load|ment[\W_]*(?:method|option)s?(?![a-z]))|buy|sell(?!er)|bid(?![a-z])|book(?!s|let|shop|store|case|mark|ish)|trade(?!mark)|rent(?!al)|hire|charge(?!r)|refund|deposit|spend|tip(?![a-z])|
    send|post(?=[\W_]*$|[-_ ](?!\d)|(?:to|comment|reply|message)(?![a-z]))|shar(?:e(?![a-z])|ing)|repl(?:y|ies)|comment(?!ary)|vote|like(?!ly|ness)|follow(?!ing|er)|report[-_ ](?:it|this|user|abuse)|invit|join(?!t)|enrol|renew|reserv|sign[\W_]*(?:in|out|up|off|on|now)?(?![a-z])|log[\W_]*(?:in|out|on|off)(?![a-z])|opt[\W_]*(?:in|out)(?![a-z])|
    allow(?!ance)|grant(?!s(?![a-z]))|consent|permit|enable|disabl|paus(?:e|ing)|resume|suspend|restart|run(?![a-z])|stop(?![a-z])|start[-_ /]+(?=\w)|api(?![a-z])|verify|validate|claim(?!s(?![a-z]))|creat(?:e|ing)(?!d)|updat(?:e|ing)(?!s|d)|edit(?!ion|or)|sav(?:e|ing)(?!s)|chang(?:e|ing)(?!s|log)|set[-_ ]+(?=\w)|add(?![a-z])|apply|reset|clear(?!ance)|eras|empty|wipe|purge|drop(?!s|box)|kill|clos(?:e(?![a-z])|ing)|finish|complet(?:e|ing)(?!ly)|place[-_ ]+(?=\w)|proceed|perform|
    kauf(?!haus|leute|mann)|zahl(?:e|ung)(?!n)|entfern(?:e|t)|absend|abschick|buch(?:en|ung)(?!s)|spende|teile[nr]?(?![a-z])|payer|envoyer|pagar)""", re.X)
# What a query may hold and still be plainly for reading. Everything else is asked about.
READS = re.compile(r'page|p|q|query|search|sort|order_by|lang|tab|start|offset|limit|view|utm_\w+')


def acting(address, label=''):
    """Why opening this address may do more than show something, or ''. It goes by the words and by what is handed over: a site can do something at any address,
    and nobody can see that from here. Whether the owner named the address is for the caller to know."""
    def clear(text):
        for _ in range(8):
            text, was = urllib.parse.unquote(text), text
            if text == was: break
        else: raise ValueError
        text = ''.join(c for c in unicodedata.normalize('NFKC', text) if unicodedata.category(c) != 'Cf')
        if any(unicodedata.category(c) in ('Cc', 'Cn', 'Co') or c == '\ufffd' for c in text): raise ValueError
        return text

    def word(text):
        apart = re.sub(r'(?<=[^\W\d_])(?=\d)|(?<=[a-zäöüß\d])(?=[A-ZÄÖÜ])|(?<=[A-Z])(?=[A-Z][a-z])', ' ', text)
        found = ACTS.search(text.lower()) or ACTS.search(apart.lower())
        return 'It has the word “%s”.' % re.sub(r'[\W_]+', ' ', found[0]).strip() if found else ''

    try:
        u = urllib.parse.urlsplit(str(address)); path, tail = clear(u.path), clear(u.fragment)
        pairs = [[clear(x.replace('+', ' ')) for x in p.partition('=')[::2]] for p in re.split('[&;]', u.query) if p]
        if why := word(path) or word(tail) or word(clear(str(label))): return why
    except ValueError: return 'It cannot be read in full.'
    if '=' in path + tail: return 'It hands something over to the site.'
    pairs = [(k.lower(), v) for k, v in pairs]
    if len({k for k, _ in pairs}) < len(pairs): return 'It hands over the same thing twice.'
    own = [k for k, _ in pairs if not k.startswith('utm_')]
    for k, v in pairs:
        if (own == ['id'] == [k] or own == ['curid'] == [k] and (u.hostname or '').endswith('.wikipedia.org')) and re.fullmatch('[0-9]{1,20}', v): continue
        if not READS.fullmatch(k): return 'It hands something over to the site.'
        if k in ('q', 'query', 'search') or k.startswith('utm_'):          # what somebody looks for can be any word
            if '=' in v or len(v) > 200: return 'It hands over a long or unusual text to the site.'
        elif why := word(v): return why
        elif not re.fullmatch(r'[\w .,:-]{0,60}', v): return 'It hands over a long or unusual text to the site.'
    return ''


def repeats(address):
    """Why a page that was read once is not opened again and again by itself, or ''. A size or a colour in its query shows the same page each time; a word there that does something would do it each time."""
    query = urllib.parse.urlsplit(str(address)).query
    if m := re.search(r'(?i)(?:^|[&;?_-])(?:cart|basket|bag|warenkorb|token|session|auth|otp)(?=[=&;_-]|$)', query): return 'It has the word “%s”.' % re.sub(r'\W|_', '', m[0]).lower()
    return acting('https://a.example/' + re.sub('[=&;?#+]', ' ', query)) if query else ''


def changed(before, after):
    """What a look at the window can say about a step without a result of its own to look for. That something is different is never proof: a clock, a
    message or another program changes a window too. The third value says that something did change: such a step is not counted as one without any effect."""
    if not before:
        return 'unknown', 'There was no earlier reading to compare with.'
    if mark(before) != mark(after):
        return 'unknown', 'The window looks different from before, but nothing shows that this step did it.', True
    return 'unknown', 'The window looks the same as before.'
