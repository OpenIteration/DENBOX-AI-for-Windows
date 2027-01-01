"""The way to the small native helper that watches one approved game window and presses only the keys of a short lease (Mac: game/, docs/GAME_INPUT.md).

- Shared with Windows: how the helper is started and how the bytes travel is handed in as `launch`. It gives a link with send(bytes), recv() (b'' at the end),
  ring(answer) (the memory with the pictures) and close(). mac() below makes the one for the Mac.
- Every message is checked here before it goes out, and every answer and event before anybody sees it. The helper checks its side with the same table.
- Nothing is asked for twice and nothing waits in line: an act that got no answer in a second ends the connection, and the helper then lets go of everything.
- A refusal is an answer, not an error: {'refused': code, 'why': a sentence}. Lost: the helper is gone. ValueError: a message that must not be sent."""
import base64, contextlib, json, math, re, struct, threading, time

VERSION = 1
WIDEST, ANSWER = 16_384, 2_000_000   # the longest line to the helper and from it
SLOT = struct.Struct('<4sIQQQIII20x')   # magic, version, seq, captured_ns, delivered_ns, w, h, flags: 64 bytes, then w * h * 3 bytes RGB
BLACK, SAME, RESIZED = 1, 2, 4
BIG, TIME = 2 ** 53 - 1, 2 ** 62 - 1   # numbers, and nanoseconds of the clock: 2 ** 53 of those are over after 104 days without a restart
BUTTONS, AXES = ('mouse_left', 'mouse_right', 'mouse_middle'), ('mouse_x', 'mouse_y', 'wheel', 'pointer')
KEYS = (*'abcdefghijklmnopqrstuvwxyz0123456789', *('f%d' % n for n in range(1, 11)), *('pad_%d' % n for n in range(10)), 'up', 'down', 'left', 'right', 'space', 'return', 'escape', 'tab', 'backspace', 'shift', 'right_shift',
        'ctrl', 'right_ctrl', 'alt', 'right_alt', 'comma', 'period', 'slash', 'semicolon', 'quote', 'minus', 'equals', 'left_bracket', 'right_bracket', 'backslash', 'grave')
# What a request may hold. i whole number, n number, t text (at most so many characters), w one of these words, K names of keys (at most so many), W words of
# these, R parts of the picture, L languages. ? may be left out. The same table stands in game/desk.swift.
FORMS = {
    'status': {}, 'beat': {}, 'windows': {}, 'unwatch': {}, 'neutral': {},
    'ask': {'what': 'w access|listen|screen'},
    'bind': {'window': 'i 1 4294967295', 'pid': 'i 2 99999999', 'started': 'i 1 9007199254740991'},
    'watch': {'fps': 'i 1 60', 'w': 'i 32 320', 'h': 'i 32 320'},
    'look': {'x': 'n 0 1', 'y': 'n 0 1', 'w': 'n 0 1', 'h': 'n 0 1', 'most': 'i 16 1600'},
    'ocr': {'regions': 'R 8', 'langs': 'L 6 ?'},
    'lease': {'lease': 't 64', 'task': 't 64', 'revision': 'i 0 1000000000', 'keys': 'K 100', 'long': 'K 100 ?', 'buttons': 'W mouse_left|mouse_right|mouse_middle ?', 'axes': 'W mouse_x|mouse_y|wheel|pointer ?', 'theirs': 'K 100 ?', 'their_mouse': 'i 0 1 ?',
              'until_ns': 'i 1 4611686018427387903', 'hold_ms': 'i 20 250', 'rate': 'i 1 60', 'step': 'i 0 200', 'way': 'w app|session ?'},
    'act': {'lease': 't 64', 'revision': 'i 0 1000000000', 'seq': 'i 1 9007199254740991', 'basis': 'i 1 9007199254740991', 'basis_ns': 'i 1 4611686018427387903', 'kind': 'w down|keep|up|pulse|move|button|wheel|point', 'key': 't 24 ?', 'ms': 'i 1 1500 ?',
            'dx': 'i -200 200 ?', 'dy': 'i -200 200 ?', 'x': 'n 0 1 ?', 'y': 'n 0 1 ?'},
    'revoke': {'why': 't 80'},
    'known': {'at': 't 4000', 'here': 't 4000'}, 'barred': {'bundle': 't 300', 'name': 't 300', 'path': 't 4000'}}
# What each kind of act must and may say beside lease, revision, seq, basis, basis_ns and kind.
NEEDS = {'down': ({'key'}, {'key', 'ms'}), 'keep': ({'key'}, {'key'}), 'up': ({'key'}, {'key'}), 'pulse': ({'key', 'ms'}, {'key', 'ms'}), 'button': ({'key'}, {'key', 'ms'}),
         'move': ({'dx', 'dy'}, {'dx', 'dy'}), 'wheel': ({'dy'}, {'dx', 'dy'}), 'point': ({'x', 'y'}, {'x', 'y'})}
# What comes back. N: names of keys. Any further field is refused, so a new one has to be added here first.
FREED = {'keys': 'N', 'left': 'N', 'stuck': 'N', 'asked_ns': 'i 0 %d' % TIME, 'done_ns': 'i 0 %d' % TIME}
OVER = dict(FREED, why='t 80', over='b', lease='t 64')
OK = {'ok': 'b'}
ANSWERS = {
    'status': {'access': 'b', 'listen': 'b', 'screen': 'b', 'hotkey': 'b', 'locked': 'b', 'lease': 't 64', 'held': 'N', 'now_ns': 'i 1 %d' % TIME, 'bound': 'b', 'made': 'b ?'}, 'beat': {'now_ns': 'i 1 %d' % TIME}, 'ask': OK, 'unwatch': OK, 'windows': {'windows': 'windows'},
    'bind': {'ok': 'b', 'bounds': 'box', 'front': 'b'}, 'watch': {'ring': 't 200', 'slots': 'i 4 4', 'slot': 'i 64 400000', 'w': 'i 32 320', 'h': 'i 32 320'},
    'look': {'png': 'png', 'w': 'i 1 1600', 'h': 'i 1 9000', 'seq': 'i 1 %d' % BIG, 'captured_ns': 'i 1 %d' % TIME}, 'ocr': {'lines': 'lines', 'seq': 'i 1 %d' % BIG, 'captured_ns': 'i 1 %d' % TIME},
    'lease': {'ok': 'b', 'since_ns': 'i 1 %d' % TIME, 'held': 'N'}, 'act': {'sent_ns': 'i 1 %d' % TIME, 'until_ns': 'i 1 %d ?' % TIME}, 'neutral': FREED, 'revoke': OVER,
    'known': {'known': 'b', 'own': 'b', 'caller': 't 5000'}, 'barred': {'barred': 'b', 'launcher': 'b', 'guarded': 'b', 'other': 'b', 'game': 'b'}}
AT = {'at': 'i 0 %d' % TIME}
EVENTS = {'taken': dict(AT, by='w key|mouse', name='t 40'), 'stop': AT, 'front': dict(AT, **{'is': 'b'}), 'gone': AT, 'resized': dict(AT, w='i 1 320', h='i 1 320'), 'black': AT, 'frozen': AT, 'slept': AT, 'released': OVER}
WINDOW = {'window': 'i 1 4294967295', 'pid': 'i 2 99999999', 'started': 'i 1 %d' % BIG, 'app': 't 200', 'bundle': 't 200', 'title': 'any 300', 'bounds': 'box', 'full': 'b', 'minimised': 'b', 'role': 't 20', 'game': 'b'}   # game: it says so itself, or lies where a shop for games puts them
LINE = {'text': 'any 300', 'x': 'near', 'y': 'near', 'w': 'near', 'h': 'near', 'sure': 'n 0 1'}
WHY = {
    'form': 'The helper did not understand the message.', 'stranger': 'DENBOX Game works only for the DENBOX AI app it came with.', 'busy': 'The helper still has too much to do.',
    'unbound': 'No game window was chosen.', 'gone': 'The game window is not there any more.', 'barred': 'That program is never controlled by DENBOX.', 'launcher': 'That is a program that starts or sells games. Choose the window of the game itself.',
    'ordinary': 'That program is for something else than playing, so DENBOX does not press keys in it.',
    'guarded': 'This game brings a guard against automation, so DENBOX does not touch it.', 'front': 'The game window is not in front.', 'covered': 'Something lies over the game window.', 'outside': 'The pointer is not in the game window.', 'locked': 'The screen is locked.',
    'screen': 'macOS does not allow DENBOX Game to see the window yet (Screen Recording).', 'capture': 'The window could not be captured.', 'blind': 'There is no picture of the game yet.', 'unread': 'The system refused to read the picture.', 'memory': 'There is no memory for the pictures.',
    'deaf': 'DENBOX Game could not notice your own keys and mouse, so it presses nothing (Accessibility).', 'backup': 'The second process that lets go of the keys is not there, so nothing is pressed.', 'second': 'There is a lease already.', 'stuck': 'A key could not be let go yet.',
    'again': 'After you took over or stopped, a new yes is needed.', 'time': 'The time of this lease does not fit.', 'shared': 'The same key was given to both, or a long key is not in the lease.', 'person': 'You are at the controls.', 'over': 'The lease is over.', 'revision': 'This belongs to an earlier plan.',
    'order': 'This came too late: a newer act was there first.', 'stale': 'It rests on a picture that is too old or not known.', 'caret': 'A text field has the caret.', 'unsure': 'It cannot be told whether a text field has the caret.', 'secret': 'Somewhere a password is being typed, so the system keeps the keyboard secret.', 'key': 'That key or movement is not in the lease.',
    'theirs': 'You hold that key.', 'held': 'That key is down already.', 'loose': 'That key is not down any more.', 'long': 'That is longer than the lease allows.', 'chord': 'Together these keys could be a shortcut of the system.', 'rate': 'Too many events in a second.', 'step': 'That movement is larger than the lease allows.',
    'unsent': 'The event could not be made.'}
KIND = re.compile(r'[a-z_]+')
ENDS = {'taken', 'stop', 'gone', 'slept'}   # after these events there is no lease, whatever else was on its way
# Programs that are for something else than playing: talk, letters, office, files, and everything of Apple but its chess. The same list stands in game/who.swift, which also looks at the kind that a program gives itself.
OTHERS = [
    r'^com\.apple\.(?!chess$)',
    r'^(com\.microsoft\.(word|excel|powerpoint|outlook|onenote|teams|onedrive|to-?do|rdc|skype)|com\.skype|com\.tinyspeck|net\.whatsapp|ru\.keepcoder|org\.telegram|org\.whispersystems|com\.hnc\.discord|us\.zoom|com\.cisco|com\.webex|com\.facebook|com\.viber|jp\.naver\.line|com\.tencent\.(xin|qq|wework|meeting)|com\.wechat|im\.riot|io\.element|com\.readdle|com\.airmail|it\.bloop|com\.superhuman|com\.postbox|org\.mozilla|com\.google|com\.dropbox|com\.box\.|com\.amazon|com\.ebay|com\.paypal|com\.stripe|com\.shopify|com\.adobe|com\.figma|com\.bohemiancoding|com\.canva|com\.linear|com\.atlassian|com\.asana|com\.todoist|com\.culturedcode|com\.flexibits|com\.omnigroup|com\.evernote|notion|md\.obsidian|net\.shinyfrog|com\.agiletortoise|org\.libreoffice|org\.openoffice|com\.spotify|org\.videolan|com\.docusign|com\.intuit)',
    r'^(mail|messages|facetime|notes|calendar|reminders|contacts|finder|textedit|preview|pages|numbers|keynote|photos|music|tv|books|news|maps|phone|(microsoft )?(word|excel|powerpoint|outlook|onenote|teams)|google (docs|sheets|slides|drive|chat|meet)|slack|whatsapp|telegram|signal|discord|skype|zoom( workplace|\.us)?|webex|messenger|wechat|line|viber|element|thunderbird|spark( mail)?|airmail|superhuman|proton ?mail|mimestream|fantastical|things( \d)?|todoist|omnifocus|evernote|notion( calendar| mail)?|obsidian|bear|drafts|libreoffice|openoffice|dropbox|onedrive|figma|sketch|canva|linear|jira|asana|trello|spotify|vlc|paypal|amazon|ebay)$']
_OTHER = [re.compile(p, re.I) for p in OTHERS]


class Lost(Exception):
    """The helper is not there any more. It has let go of everything, or its second process has."""


class Unsent(Lost):
    """The same, and this message never went out."""


# A program that says that it is a game may have a name like Hyper Light Drifter, Hello Kitty Island Adventure or Metro Exodus. It is left alone if its whole name is one of those that are never touched, or if its maker is. The same in game/who.swift.
MAKERS = r'^local\.(denbox|harbor)|^com\.(anthropic|openai|google|microsoft\.edgemac|brave|operasoftware|vivaldi|parallels|vmware|1password|agilebits|bitwarden|coinbase|teamviewer)\b|^com\.apple\.(?!chess$)|^org\.(mozilla|chromium|torproject|keepassxc)\b|^net\.kovidgoyal\b|^com\.googlecode\.iterm'
_MAKERS = re.compile(MAKERS, re.I)


def alone(bundle, name, rules):
    """Why a program that says it is a game is left alone all the same, or ''. rules: those of control.py, [(what to look for, why)]."""
    name = str(name).strip()
    return next((why for rule, why in rules if re.fullmatch('(?:%s)' % rule.pattern, name, re.I)), '') or ('DENBOX never looks at a program of this maker.' if _MAKERS.search(str(bundle)) else '')


def other(bundle, name, game=False):
    """Whether this program is for something else than playing. game: it says itself that it is one; then only its number, not a name like Bear, speaks against it."""
    return any(p.search(str(bundle)) or not game and p.search(str(name).strip()) for p in _OTHER)


def fits(value, rule, sent=False):
    """Whether one field is what the table says. For both directions."""
    r = rule.split(' ')
    kind = r[0]
    number = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    if kind == 'i':
        return isinstance(value, int) and not isinstance(value, bool) and int(r[1]) <= value <= int(r[2])
    if kind == 'n':
        return number and float(r[1]) <= value <= float(r[2])
    if kind == 'near':   # a place in the picture; Vision goes a hair over the edge
        return number and -.05 <= value <= 1.05
    if kind == 'b':
        return isinstance(value, bool)
    if kind in ('t', 'any'):
        return isinstance(value, str) and len(value) <= int(r[1]) and (kind == 'any' or not any(ord(c) < 32 or ord(c) == 127 for c in value))
    if kind == 'w':
        return isinstance(value, str) and value in r[1].split('|')
    if kind == 'box':
        return isinstance(value, list) and len(value) == 4 and all(isinstance(v, int) and not isinstance(v, bool) and abs(v) < 10 ** 6 for v in value)
    if kind == 'png':
        return isinstance(value, str) and len(value) <= 1_400_000 and value.startswith('iVBORw0KGgo') and len(value) % 4 == 0
    if kind in ('windows', 'lines'):
        return isinstance(value, list) and len(value) <= 200 and all(right(v, WINDOW if kind == 'windows' else LINE) for v in value)
    if not isinstance(value, (list, tuple)):
        return False
    if kind == 'R':
        return 0 < len(value) <= int(r[1]) and all(isinstance(p, (list, tuple)) and len(p) == 4 and all(fits(v, 'n 0 1') for v in p) and p[2] > .004 and p[3] > .004 for p in value)
    if not all(isinstance(v, str) for v in value) or len(set(value)) != len(value):
        return False
    if kind == 'K':
        return len(value) <= int(r[1]) and all(v in KEYS for v in value)
    if kind == 'N':
        return all(v in KEYS or v in BUTTONS or v == 'another key' for v in value)
    if kind == 'W':
        return all(v in r[1].split('|') for v in value)
    if kind == 'L':
        return len(value) <= int(r[1]) and all(re.fullmatch(r'[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*', v) for v in value)
    return False


def right(value, form):
    """Whether an object has exactly the fields of a form."""
    return isinstance(value, dict) and not set(value) - set(form) and all(fits(value[k], rule) if k in value else rule.endswith('?') for k, rule in form.items())


def request(op, fields):
    """The fields of a request, checked. ValueError if it must not be sent."""
    if op not in FORMS:
        raise ValueError('There is no request of the name %r.' % (op,))
    q = {k: list(v) if isinstance(v, (tuple, set, frozenset)) else v for k, v in fields.items() if v is not None}
    for k in set(q) | set(FORMS[op]):
        if k not in FORMS[op]:
            raise ValueError('%s has no %s.' % (op, k))
        if k not in q and not FORMS[op][k].endswith('?') or k in q and not fits(q[k], FORMS[op][k]):
            raise ValueError('%s of %s does not fit: %r' % (k, op, q.get(k)))
    if op == 'act':
        must, may = NEEDS[q['kind']]
        given = set(q) - {'lease', 'revision', 'seq', 'basis', 'basis_ns', 'kind'}
        if must - given or given - may:
            raise ValueError('%s needs %s and may have %s.' % (q['kind'], ', '.join(sorted(must)), ', '.join(sorted(may))))
        if 'key' in q and q['key'] not in KEYS + BUTTONS:
            raise ValueError('There is no key of the name %r.' % q['key'])
    return q


def once(pairs):
    """For json.loads: an object that names a field twice is no answer."""
    d = dict(pairs)
    if len(d) != len(pairs):
        raise ValueError('twice')
    return d


def never(text):
    raise ValueError(text)


class Wire:
    """launch() starts the helper and gives the link to it. told(event) is called from the thread that reads, right after an event came: it must be quick and must ask nothing here.
    {'event': 'lost'} is told when the helper is gone and nobody here had asked for that. After it, and after close(), no other one is started: whoever wants one takes a new Wire, or restart()."""
    PATIENCE = dict(act=1, neutral=1, revoke=1, beat=2, lease=3, watch=12, ocr=60)

    def __init__(self, launch, told=None, beat=.15, clock=time.monotonic_ns):
        self.shut, self.lost, self.starting = False, False, threading.Lock(); self.launch, self.told, self.every, self.now = launch, told or (lambda e: None), beat, clock   # now(): the clock of every time here; Windows hands in time.perf_counter_ns
        self.lock, self.viewing, self.news, self.link = threading.RLock(), threading.Lock(), threading.Condition(), None
        self.n, self.waiting, self.answers, self.over = 0, {}, {}, True
        self.ring, self.box, self.stride, self.seen, self.revision, self.live, self.odd = None, None, 0, (0, 0), 0, None, 0

    # ---- the connection
    def alive(self):
        return self.link is not None and not self.over

    def open(self):
        with self.starting:   # not the lock of the messages: closing waits for no start, and a helper that comes too late is sent away
            if self.alive():
                return
            if self.shut or self.lost:
                raise Unsent('The helper for games is not running any more.')
            link = self.launch()
            with self.lock:
                if self.shut:
                    link.close()
                    raise Lost('The helper for games was closed.')
                with self.news:
                    self.waiting, self.answers, self.over, self.link, self.live = {}, {}, False, link, None
            threading.Thread(target=self.read, args=(link,), daemon=True, name='game-read').start()
            threading.Thread(target=self.beat, args=(link,), daemon=True, name='game-beat').start()

    def close(self):
        """Ends the helper, for good. It lets go of everything first."""
        self.shut = True
        self.end()

    def restart(self):
        """Only before anything was allowed: macOS gives some permissions only to a program that starts anew."""
        self.end()

    def gone(self):
        """The helper ended by itself, or answers no more: told once."""
        with self.lock:
            if self.shut or self.lost:
                return
            self.lost = True
        with contextlib.suppress(Exception):
            self.told(dict(event='lost'))

    def end(self):
        with self.lock:
            link, self.link, self.live = self.link, None, None
            self.drop()
        if link:
            link.close()
        with self.news:
            self.over = True
            self.news.notify_all()

    def drop(self):
        ring, self.ring, self.box = self.ring, None, None
        if ring is not None:
            with contextlib.suppress(BufferError, AttributeError, OSError):
                ring.close()

    def read(self, link):
        rest = b''
        try:
            while (more := link.recv()):
                rest += more
                *lines, rest = rest.split(b'\n')
                if len(rest) > ANSWER:
                    break   # no answer is that long: this is not our helper
                for line in lines:
                    self.take(line)
        except OSError:
            pass
        with self.news:
            mine = self.link is link
            if mine or self.link is None:
                self.over, self.live = True, None
            self.news.notify_all()
        if mine:   # else it was closed from here
            self.gone()
        link.close()

    def take(self, line):
        try:
            v = json.loads(line, object_pairs_hook=once, parse_constant=never)
        except (ValueError, RecursionError):
            self.odd += 1
            return
        if isinstance(v, dict) and 'event' in v:
            name = v.pop('event')
            if not isinstance(name, str) or name not in EVENTS or not right(v, EVENTS[name]):
                self.odd += 1
                return
            if name in ENDS or name == 'released' and v['over'] or name == 'front' and not v['is']:
                self.live = None
            with contextlib.suppress(Exception):   # what listens must not end the reading: the next line may be the one that matters
                self.told(dict(v, event=name))
            return
        with self.news:
            op = self.waiting.pop(v.get('id'), None) if isinstance(v, dict) and isinstance(v.get('id'), int) else None
            if op is None:
                self.odd += 1
                return
            n = v.pop('id')
            if 'refused' in v:
                code = v['refused'] if isinstance(v['refused'], str) and v['refused'] in WHY else 'form'
                last = v.get('last')
                v = dict(refused=code, why=WHY[code], **({'last': last} if isinstance(last, str) and len(last) < 40 else {}))
            elif not right(v, ANSWERS.get(op, {})):
                self.odd += 1
                v = dict(refused='form', why='The answer of the helper does not fit.')
            self.answers[n] = v
            self.news.notify_all()

    def beat(self, link):
        """A sign of life while a lease runs. If this program stops, the signs stop, and the helper lets go."""
        while self.link is link and not self.over:
            if self.live:
                with contextlib.suppress(Lost, ValueError):
                    self.ask('beat')
            time.sleep(self.every)

    def ask(self, op, /, halt=None, **fields):
        """halt(): looked at in the very moment before the message goes out; true sends nothing."""
        q = request(op, fields)
        line = json.dumps(dict(q, op=op), allow_nan=False).encode()
        if len(line) > WIDEST - 24:
            raise ValueError('The message is too long.')
        if op not in ('act', 'neutral', 'revoke', 'beat', 'lease') and not self.alive():   # these never start a helper: there is nothing held in a new one
            self.open()
        with self.lock:
            link = self.link
            if not self.alive() or halt and halt():
                raise Unsent('The helper for games is not running.')
            with self.news:
                self.n += 1
                n = self.n
                self.waiting[n] = op
            try:
                link.send(line[:-1] + b', "id": %d}\n' % n)
            except OSError:
                raise Lost('The helper for games was closed.') from None
        end = time.monotonic() + self.PATIENCE.get(op, 10)
        with self.news:
            while n not in self.answers:
                left = end - time.monotonic()
                if self.over or self.link is not link:
                    raise Lost('The helper for games was closed.')
                if left <= 0:
                    break
                self.news.wait(left)
            else:
                return self.answers.pop(n)
            self.waiting.pop(n, None)
        if op in ('act', 'neutral', 'revoke', 'beat', 'lease'):   # who does not answer here may be holding a key: ending the connection lets go of it
            self.end()
            self.gone()
        raise Lost('The helper for games did not answer.')

    # ---- what can be asked. Each gives the answer as a dict, or {'refused': code, 'why': sentence}.
    def status(self): return self.ask('status')
    def permit(self, what): return self.ask('ask', what=what)   # the system asks its question: only after the person pressed for it
    def windows(self): v = self.ask('windows'); return v.get('windows', v)

    def bind(self, window, pid, started):
        v = self.ask('bind', window=window, pid=pid, started=started)
        if v.get('refused') != 'second':   # during a lease the window stays, and its pictures too
            self.drop()
        return v

    def watch(self, fps=30, w=320, h=200):
        """From now on frame() has pictures of at most w × h, in the shape of the window."""
        with self.viewing:   # not the lock of the messages: while the first picture is awaited, letting go must still get through
            self.drop()
            v = self.ask('watch', fps=fps, w=w, h=h)
            if 'refused' in v:
                return v
            if v['slot'] < SLOT.size + w * h * 3 or (v['w'], v['h']) != (w, h):
                return dict(refused='form', why='The answer of the helper does not fit.')
            try:
                self.ring = self.link.ring(v)
            except (OSError, ValueError, AttributeError):
                return dict(refused='memory', why=WHY['memory'])
            self.box, self.stride, self.seen = (w, h), v['slot'], (0, 0)
            return v

    def unwatch(self): self.drop(); return self.ask('unwatch')

    def frame(self):
        """The newest whole picture as (seq, captured_ns, w, h, RGB bytes, flags), or None. Older ones are never given, and there is no line of them.
        The same seq again means that no newer one has come: it is no new observation. Flag 2: newly looked at, and nothing had changed."""
        ring, box, stride = self.ring, self.box, self.stride
        if ring is None or box is None:
            return None
        for _ in range(6):   # the helper may be writing over the one that is being read; then there is a newer one
            best = None
            try:
                for k in range(4):
                    v = SLOT.unpack_from(ring, k * stride)
                    if v[0] == b'DBXG' and v[1] == VERSION and v[2] and (best is None or v[2] > best[1][2]):
                        best = k, v
                if best is None:
                    return None
                k, (_, _, seq, captured, delivered, w, h, flags) = best
                if not (0 < w <= box[0] and 0 < h <= box[1]) or seq < self.seen[0] or seq > self.seen[0] and captured <= self.seen[1]:
                    return None
                pixels = ring[k * stride + SLOT.size:k * stride + SLOT.size + w * h * 3]
                if SLOT.unpack_from(ring, k * stride)[2] == seq:
                    self.seen = seq, captured
                    return seq, captured, w, h, bytes(pixels), flags
            except (ValueError, struct.error):   # closed in between
                return None
        return None

    def look(self, x=0, y=0, w=1, h=1, most=960):
        """A closer look at a part of the last picture, as PNG bytes in `png`."""
        v = self.ask('look', x=x, y=y, w=w, h=h, most=most)
        if 'png' in v:
            v['png'] = base64.b64decode(v['png'])
        return v

    def ocr(self, regions=((0, 0, 1, 1),), langs=None): return self.ask('ocr', regions=[list(r) for r in regions], langs=langs)

    def lease(self, lease, task, revision, keys=(), axes=(), buttons=(), until_ns=0, hold_ms=150, rate=30, step=0, long=(), theirs=(), their_mouse=False, way='app'):
        """The right to press these keys for a while. `long`: those that a pulse may hold for up to 1.5 s. `theirs`: keys that the person goes on using
        themselves, `their_mouse`: the mouse too; any other key of theirs takes the controls over."""
        v = self.ask('lease', lease=lease, task=task, revision=revision, keys=keys, long=long, buttons=buttons, axes=axes, theirs=theirs, their_mouse=int(their_mouse), until_ns=until_ns, hold_ms=hold_ms, rate=rate, step=step, way=way)
        if v.get('ok'):
            self.live, self.revision = lease, revision
        return v

    def act(self, lease, seq, basis, basis_ns, kind, key=None, ms=None, dx=None, dy=None, x=None, y=None, revision=None, halt=None):
        """One act. basis and basis_ns: the picture it rests on, as frame() gave it. {'sent_ns': when it was posted}: no proof that the game took it."""
        v = self.ask('act', lease=lease, revision=self.revision if revision is None else revision, seq=seq, basis=basis, basis_ns=basis_ns, kind=kind, key=key, ms=ms, dx=dx, dy=dy, x=x, y=y, halt=halt)
        if v.get('refused') == 'over':
            self.live = None
        return v

    def neutral(self): return self.ask('neutral')
    def revoke(self, why='done'): self.live = None; return self.ask('revoke', why=re.sub(r'[\x00-\x1f\x7f]', ' ', str(why))[:80])   # never fails for its words


# ---- the Mac
class SocketLink:
    """A private socket of this account. The helper hands over the memory with the pictures beside its answer; it has no name and no file."""
    def __init__(self, link):
        import collections
        self.link, self.handles, self.gate = link, collections.deque(maxlen=4), threading.Lock()

    def send(self, data):
        with self.gate:
            self.link.sendall(data)

    def recv(self):
        import os, socket
        data, handles, _, _ = socket.recv_fds(self.link, 65536, 4)
        for h in handles:
            if len(self.handles) == self.handles.maxlen:
                os.close(self.handles.popleft())
            self.handles.append(h)
        return data

    def ring(self, answer):
        import mmap, os
        h = self.handles.pop()
        try:
            return mmap.mmap(h, answer['slots'] * answer['slot'], access=mmap.ACCESS_READ)
        finally:
            os.close(h)

    def close(self):
        import os, socket
        with contextlib.suppress(OSError):
            self.link.shutdown(socket.SHUT_RDWR)
        self.link.close()
        while self.handles:
            os.close(self.handles.popleft())


def mac(app='game/DENBOX Game.app', start=None):
    """For Wire(launch=mac()): starts the helper through macOS, so that it counts as its own program with its own permissions. `start(path)` replaces that in tests."""
    def launch():
        import pathlib, socket, subprocess, tempfile
        go = start or (lambda path: subprocess.run(['/usr/bin/open', '-n', '-g', str(pathlib.Path(app).resolve()), '--args', path], check=True, capture_output=True, timeout=20))
        with tempfile.TemporaryDirectory(prefix='dnbx-') as d, socket.socket(socket.AF_UNIX) as door:
            door.bind(d + '/s')
            door.listen(1)
            door.settimeout(15)
            try:
                go(d + '/s')
                link, _ = door.accept()
            except (OSError, subprocess.SubprocessError):
                raise Lost('DENBOX Game could not be started.') from None
        link.settimeout(None)
        return SocketLink(link)
    return launch
