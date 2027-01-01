"""Puts an ordinary message about a game (gamewish.py) into the place of the agent (agent.py): one message, one yes, one running line, one end. It joins three parts that do not know each other:
the player (gameplay.py) proposes and holds keys, the permission (class Play in gate.py) says whether it may, the helper (gamewire.py) presses. Shared by all systems: the helper is handed in.

- Nothing starts from a word that was half heard, from a page, a game or a model. Only a finished message of the person starts, and only their yes on the card that they saw.
- What was reached in a game is the person's: a key that would begin the game or a level again goes out only if they asked for that on the card, and once (class Anew). The player has no say in it.
- The end is the end here, whoever tells it: every end of a lease that was not asked for here, sleep and a locked screen after the yes, a helper that is gone. The player is told of it, and asked nothing.
- Letting go waits for nothing: the hand is dead from the moment that a word, a key, a button or another window ends it, whatever the model or the player does then. Every end is for good; going on takes a new yes.
- What came of it is what the player saw, with the evidence. Without evidence nothing is called done, and whether the game saved is said apart from that.
- Kept for later: checkpoints/<number>/game.json, what was asked and how it ended, erased with the message. Pictures and heard words are not kept."""
import inspect, json, os, pathlib, queue, re, runpy, sys, threading, time, traceback, types
P = pathlib.Path; HERE = P(__file__).resolve().parent
WISH = runpy.run_path(str(HERE / 'gamewish.py'))
MODE, STATE = 'Chat', 'game.json'
MINUTES, MOST, TRIES, FRONT = 10, 15, 3, 180   # of one yes, unless the person says less or more; the longest one yes lasts; seconds to click into the game
USUAL = ('up', 'down', 'left', 'right', 'space', 'return', 'escape', 'tab', 'shift', 'ctrl', *'abcdefghijklmnopqrstuvwxyz', *'0123456789')   # what a game may ask for. The keys that it really uses are known only when it was looked at, so the card names the most it can be
KEYS_SAID = 'Letters, digits, the arrow keys, Space, Return, Escape, Tab, Shift and Control. Only those that this game uses, each for 1.5 seconds at most without a new look'
NEVER = 'Online or ranked play, buying, chat, accounts, terms, overwriting a save, permanent choices'   # on every card, in the same words
WIRED = {'control': 'ctrl', 'delete': 'backspace', ',': 'comma', '.': 'period', '/': 'slash', ';': 'semicolon', '-': 'minus', '=': 'equals'}   # the names of gameknow.py → those of gamewire.py
AXES = dict(steer='steering', throttle='the throttle', brake='the brakes', camera='the camera and the mouse', move='moving', jump='jumping', shoot='shooting')
ENDS = dict(result='When the game shows that this is done', checkpoint='At the checkpoint', zone='At that place', landed='After the landing', solved='When it is solved')
SEEN = dict(parked='standing still, ', landed='', calm='', board='', zone='')   # kinds of evidence that are no words of the game
SAID = dict(completed='Done', checkpoint_reached='Checkpoint reached', partially_completed='Partly done', handed_back='You have the controls', cancelled='Stopped', blocked='I could not go on', failed='It did not work', unknown='I cannot tell whether it worked')
AWAY = dict(taken='You pressed %s, so you have the controls.', front='Another window came to the front, so I let go.', gone='The window of the game is gone.', slept='The computer went to sleep or was locked, so I let go.', locked='The screen was locked, so I let go.', deaf='I could not notice your own keys and mouse any more, so I let go.', stop='You pressed the stop keys.',
            backup='The second process that lets go of the keys was gone, so I let go.', silent='The helper got no sign of life from DENBOX AI, so it let go.', time='The time that you allowed is over.', lost='The helper for games is not running any more.')
ASKED = dict(online='play online or ranked', buy='buy anything', chat='write in a chat or invite anybody', account='log in or use an account', terms='accept terms', save='overwrite or delete a save', choice='make a permanent choice')
SOON = .015   # seconds that the words of the person may take to be understood while a key is down
QUICK = .0005   # seconds a thread of this program keeps its turn while a game is played: the player computes much, and a stop must not wait behind it
BACK = ('mine', 'wait', 'stop', 'taken', 'front', 'time', 'locked', 'slept')   # ends after which the player still knows the game when the person says yes again. After every other end a new player begins
STEPS = ('up', 'down', 'left', 'right', 'escape', 'tab', 'shift', 'ctrl', 'w', 'a', 's', 'd')   # keys that move the light of a menu or leave it, and take no line of it
IGNORED = 'This game does not take keys from DENBOX.'
WORDS = dict(mine='You take it from here.', wait='You said wait, so I let go.', stop='You said stop.')
GTA = dict(   # only what the publisher itself says, read on that day. A new version of DENBOX looks again
    gta6='I can’t play GTA VI on this computer. It has been out since 19 November 2026 for PlayStation 5 and Xbox Series X|S only. For PC and Mac, Rockstar had announced nothing that could be found on 31 December 2026. That can change, so let me look it up if you want to be sure. I can also help you with words while you play it there.',
    gtaonline='I don’t play GTA Online. Rockstar counts software that gives an unfair advantage there as cheating, and accounts can be suspended or banned for it. I can look things up for you.',
    gta5='I don’t play GTA V, not in story mode either. Rockstar’s terms name scripts and bots among the things that they forbid, and no page of theirs that could be found on 31 December 2026 allows a program that presses keys. It is also not clear whether I may look at its screen. As long as that is not clear, I look things up and help you with words: tell me where you are in the story.',
    gta='I don’t play GTA. Rockstar’s terms name scripts and bots among the things that they forbid, and no page of theirs that could be found on 31 December 2026 allows a program that presses keys, in story mode or online. GTA VI is out for PlayStation 5 and Xbox Series X|S only. I can look things up and help you with words while you play.')


class Over(Exception):
    """The session ends here, with an outcome and a sentence."""
    def __init__(self, outcome, why, **more): super().__init__(why); self.outcome, self.why, self.more = outcome, why, more


def clean(text, most=160):
    """Words of a game, a window or a model as one line of plain text."""
    return ' '.join(''.join(c if c.isprintable() else ' ' for c in str(text)).split())[:most].strip()


BLIND = 5   # seconds without a picture after macOS or the helper said that they stopped
ON_SCREEN = re.compile(r"\b(?:watch|look at|see) (?:me|my|the screen)\b|\bmy screen\b|\bwhile i(?:'m| am)? play\w*\b|\bas i play\b")


def listed(words): return ' and '.join(filter(None, (', '.join(words[:-1]), words[-1]))) if words else ''


def unseen(end, ends_at):
    """A sentence for the card if no part can see this stopping point, or ''. Only for a player that does not say it itself."""
    t = WISH['flat'](end or '')
    if not t or re.search(r'\b(?:minutes?|minuten|minutos)\b', t) or not re.search(r'\b(?:before|bevor|vor|antes|avant|prima)\b', t) and ends_at in ENDS: return ''
    return 'I cannot see that this is about to come: %s. I stop at the end of the part, or when you say so.' % clean(end, 120)


def player():
    """The part that plays (gameplay.py), as a function that makes one session of it, or None: this copy has none.
    make(source, hand, task, title, build, tell, show, leave, journal, asks) → an object with run(), mine(why), stop(why), told(event, …). make.skills: what it can do, {name: in words}. make.modes: which of play, coach and watch it knows. make.checks(end, ends_at): '' if it can see that stopping point, else a sentence for the card. make.firsts: what it can do before it plays."""
    f = HERE / 'gameplay.py'
    if not f.exists(): return None
    G = runpy.run_path(str(f)); worlds = [v for v in G.values() if isinstance(v, type) and isinstance(getattr(v, 'SKILLS', None), dict)]

    def asked(task): return G['Task'](**{k: v for k, v in task.items() if k in inspect.signature(G['Task'].__init__).parameters})
    def make(source, hand, task, title='', build='', **more): p = G['Play'](source, hand, asked(task), G['KNOW']['Know'](title, build, sys.platform), lambda p: G['Any'](p, G['KNOW'].get('PROFILES')), **more); p.asked = asked; return p   # asked: the task of a later yes for the same player
    make.skills = {k: s.says or k for w in worlds for k, s in w.SKILLS.items()}; make.modes, make.checks, make.firsts = tuple(G.get('MODES', ('play',))), G.get('checks'), tuple(G.get('FIRSTS', ()))
    return make


class Way:
    """What one player holds of its session, and all that it holds: eyes, a hand, and words. After an end by the person and a new yes for the same window the next session takes the place of the first (Session.goes_on), so that what the player knows of the game is not lost."""
    def __init__(self, session):
        self.s = session; self.source, self.hand = Eyes(self), Reach(self)
        for n in ('tell', 'says', 'journal', 'asks'): setattr(self, n, lambda *a, _n=dict(journal='noted').get(n, n), **k: getattr(self.s, _n)(*a, **k))


class Eyes:
    """What the player sees with: pictures and the words in them, of the one window. It has no way to a key."""
    def __init__(self, way):
        for n in ('frame', 'look'): setattr(self, n, lambda *a, _n=n, **k: getattr(way.s.wire, _n)(*a, **k))
        self.ocr = lambda regions=((0, 0, 1, 1),), langs=None: way.s.anew.read(way.s.wire.ocr(regions, langs), regions)   # the host reads along


class Reach:
    """The hand of the session that holds now."""
    def __init__(self, way): self.__dict__['way'] = way
    def __getattr__(self, name): return getattr(self.__dict__['way'].s.hand, name)


class Anew:
    """What the game would do with a key: begin again, or not. It goes by the words on the screen as the helper read them, and by the pixels, and never by what the player takes the screen for. It may only refuse.
    Seen are a marked line of a menu (“Restart”, “New game”; “Start” where a game was begun already), the yes to a question about it, and a line that names the key (“R: restart”). Return is the key of menus, so it has to be clear which line it takes: the words must be newer than the last key that changes the screen.
    What it cannot see: a key whose meaning stands nowhere on the screen, a light that is no colour, words that came less than a moment ago."""
    SAYS = re.compile(WISH['FRESH'].pattern + r'|\b(?:start|begin)\b.{0,30}\b(?:again|over|anew)\b|\b(?:retry|try again|play again|again|reset|nochmal|noch einmal|erneut versuchen|wiederholen|reintentar|otra vez|de nuevo|reessayer|rejouer|riprova|rigioca|tentar de novo|jogar de novo)\b')
    BEGIN = re.compile(r'(?:start|play|begin|new)(?: (?:the )?(?:game|playing|campaign|story))?|(?:spiel )?(?:starten|beginnen)|spielen|empezar|jugar|comenzar|commencer|jouer|inizia|gioca|iniciar|comecar|jogar')
    LEFT = re.compile(r'\b(?:go on|continue|resume|last checkpoint|checkpoint|load(?: game)?|weiter\w*|fortsetzen|(?:spiel )?laden|kontrollpunkt|continuar|seguir|reanudar|cargar(?: partida)?|punto de control|continuer|reprendre|charger|dernier point|continua|riprendi|carica|carregar)\b')   # there is a game that was begun
    MENU = re.compile(LEFT.pattern + r'|\b(?:controls|options|settings|main menu|quit|exit|back|cancel|yes|no|steuerung|optionen|einstellungen|hauptmenu|beenden|zuruck|abbrechen|ja|nein|controles|opciones|ajustes|salir|volver|cancelar|si|commandes|reglages|quitter|retour|annuler|oui|non|comandi|opzioni|impostazioni|esci|indietro|annulla|sair|voltar|sim|nao)\b')
    NO = re.compile(r'(?:no|cancel|back|nein|abbrechen|zuruck|cancelar|volver|non|annuler|retour|annulla|indietro|nao|voltar)\b')
    NAMED = re.compile(r'(?:^\W*(?:[Pp]ress |[Hh]old )?[\[(]?([A-Z])[\])]?\s*[:=–—-]|^\W*[\[(]([A-Z])[\])]|[:=–—(\[-]\s*([A-Z])[\])]?\W*$|\b[Pp]ress ([A-Z])\b)')   # a letter that stands for a key
    KEYS = dict({'return': 'return|enter|eingabe(?:taste)?|intro|entree|invio'}, space='space(?: ?bar)?|leertaste|espacio|barra espaciadora|espace|spazio|espaco', escape='esc(?:ape)?', tab='tab')

    def __init__(self, session, began=False): self.s, self.lines, self.at, self.sent, self.pressed, self.began, self.since, self.n, self.kept, self.light = session, [], 0, 0, 0, began, 0, 0, set(), False   # began: a game was begun in this window before this yes; kept: letters that the game gave this meaning; light: this game marks its lines with a colour

    def read(self, r, regions=()):
        if isinstance(r, dict) and isinstance(r.get('lines'), list) and any(x <= .2 and y <= .2 and x + w >= .8 and y + h >= .8 for x, y, w, h in regions):
            try: lines = [types.SimpleNamespace(text=clean(l['text'], 200), flat=' '.join(WISH['flat'](l['text']).split()), x=l['x'], y=l['y'], w=l['w'], h=l['h']) for l in r['lines']]
            except (KeyError, TypeError): return r
            for l in lines: l.anew = bool(self.SAYS.search(l.flat)); l.key = bool(self.NAMED.search(l.text))
            self.lines, self.at = lines, r.get('captured_ns', 0)
            for l in lines:
                if l.anew and (m := self.NAMED.search(l.text)): self.kept.add(next(filter(None, m.groups())).lower())
        return r

    def went(self, key, kind, at):
        """A key went out. kind: pulse or down."""
        self.sent = at; self.began = self.began or kind == 'down' or key not in ('return', *STEPS)
        if key in ('return', 'escape', 'space', 'tab'): self.pressed = at

    def colour(self, f, l):
        """How much colour there is at the left end of this line."""
        _, _, w, h, rgb, _ = f; i = 3 * (min(h - 1, max(0, int((l.y + l.h / 2) * h))) * w + min(w - 1, max(0, int((l.x - .018) * w)))); return max(rgb[i:i + 3]) - min(rgb[i:i + 3])

    def takes(self, l, group):
        """Whether the marked line of these is this one: True, False, or None if that cannot be told. 'look': there is no picture from after the last key."""
        f = self.s.wire.frame()
        if not f or f[1] < self.sent + 60_000_000: return 'look'
        v = sorted((self.colour(f, m), m is l) for m in group)
        if len(v) > 1 and v[-1][0] >= 90 and v[-2][0] <= v[-1][0] - 60: self.light = True; return v[-1][1]
        return False if self.light and self.colour(f, l) <= 30 else None   # the line with the light could not be read, and this one has none

    def why(self, key):
        """What of this stands in the way of a press of this key now: '' nothing, 'look' the words have to be read first, else the line that it would take."""
        if key in self.kept: return '%s: restart' % key.upper()
        if key == 'return' and self.at <= self.pressed: return 'look'
        near = [l for l in self.lines if l.anew and len(l.text.split()) <= 14]
        if near and (k := self.KEYS.get(key, re.escape(key) if len(key) == 1 else None)):
            said = re.compile(r'(?:^\W*(?:press |hold |drucke? |pulsa |appuie\w* sur |premi )?(?:%s)\s*[\])]?\s*[:=–—-]|^\W*[\[(](?:%s)[\])]|\b(?:press|hit|push|drucke?|pulsa|appuie\w* sur|premi)\s+(?:the )?[\[(]?(?:%s)\b|[:=–—(\[-]\s*(?:%s)[\])]?\W*$)' % (k, k, k, k))
            if l := next((l for l in near if said.search(l.flat) or key != 'escape' and re.search(r'\b(?:any (?:key|button)|(?:beliebige|irgendeine) taste|cualquier tecla|(?:une|n\'importe quelle) touche|un tasto|qualquer tecla)\b', l.flat)), None): return l.text
        if key in STEPS: return ''
        short = [l for l in self.lines if len(l.text.split()) <= 6]; begin = [l for l in short if self.BEGIN.fullmatch(l.flat.strip(' .!>»›'))]
        for l in [l for l in near if not l.key and (l in short or l.flat.endswith('?'))] + begin:
            group = [m for m in short if m is l or not m.flat.endswith('?') and (abs(m.x + m.w / 2 - l.x - l.w / 2) < .04 or abs(m.x - l.x) < .02)]; menu = [m for m in group if m is not l and self.MENU.search(m.flat)]
            if l in begin and not l.anew and not self.began and not any(self.LEFT.search(m.flat) for m in group): continue   # a title screen, and no game yet
            if l.flat.endswith('?'):   # a question about it, and its answers
                lines = [m for m in group if m is not l]; at = [self.takes(m, lines) for m in lines] if menu else []
                if 'look' in at: return 'look'
                if menu and not any(a is True and self.NO.match(m.flat) for a, m in zip(at, lines)): return l.text
                continue
            at = self.takes(l, [m for m in group if not m.flat.endswith('?')])
            if at == 'look' and (menu or key == 'return'): return 'look'
            if at is True or at is None and (menu or key == 'return' and abs(l.x + l.w / 2 - .5) < .06): return l.text   # not clear which line is marked: then it could be this one
        return ''

    def stands(self, key):
        """The answer to a press of this key that may not go out, or None. The third time in a row, the controls go back with the question, because the player gets no further here."""
        line = self.why(key)
        if not line: return None
        if line == 'look': return dict(refused='stale', why='The words on the screen are read first.')
        try: self.s.play.anew(line); return None
        except self.s.G['Refused'] as e: why = str(e)
        now = self.s.wire.now(); self.n, self.since = (self.n + 1, self.since) if now - self.since < 10_000_000_000 and self.n else (1, now)
        if self.n >= 3 and now - self.since > 1_000_000_000:
            self.s.question = clean('This key would begin the game or a level again here (“%s”), and that can cost what you have reached. If you want that, say: “Take over again and start from the beginning.” If not, choose the other line yourself, then say “Take over again”.' % line[:80], 400); self.s.let('anew', why)
        return dict(refused='anew', why=why)


class Hand:
    """What the player presses with. Before every key it asks the permission, and it is dead for good as soon as anything ended the session. Letting go always goes through."""
    def __init__(self, session): self.s, self.l, self.name, self.dead, self.pressed, self.only, self.hush = session, None, '', '', 0, None, False

    def why(self):
        s = self.s
        return self.dead or ('Stopped.' if s.stop.is_set() else 'You have the controls.' if s.paused() else '' if self.l and s.play.holds(self.l) else s.play.why() or 'There is no permission for this now.')

    def take(self, keys, long=(), theirs=()):
        """Asks the permission for these keys: the lease, or why not. What stays with the person stands in the yes; the player only says which key that is."""
        s = self.s; now = s.here(); keys = [WIRED.get(k, k) for k in keys]; known = {a: WIRED.get(k, k) for a, k in (getattr(getattr(s.player, 'world', None), 'keys', None) or {}).items()}
        theirs = [k for k in dict.fromkeys([*(WIRED.get(k, k) for k in theirs), *(known.get(a) for a in s.play.scope['kept'])]) if k in s.G['GAMEKEYS']]; keys = [k for k in keys if k not in theirs]
        try: self.l = s.play.begin('', now, keys, long_keys=[k for k in dict.fromkeys(WIRED.get(k, k) for k in long) if k in keys], theirs=theirs, known=known)
        except s.G['Refused'] as e: return str(e)
        return dict(id=self.l['id'], minutes=self.l['seconds'] / 60, revision=self.l['revision'])

    def lease(self, lease, task, revision=None, keys=(), until_ns=0, hold_ms=250, rate=30, **more):
        """revision is not used: the number of the plan is the one of the permission, here and in act()."""
        l = self.l; no = lambda why: dict(refused='over', why=why)
        if not l or not str(lease).startswith(l['id']): return no('That lease was not given.')
        if why := self.why(): return no(why)
        r = self.s.ask('lease', lease=lease, task=l['task'], revision=l['revision'], keys=l['keys'], axes=l['axes'], buttons=l['buttons'], until_ns=min(until_ns or 1 << 62, self.s.wire.now() + int(l['seconds'] * 1e9)), hold_ms=min(hold_ms, l['hold_ms']), rate=min(rate, l['rate']), step=l['step'], long=l['long_keys'], theirs=l['theirs'], their_mouse=l['their_mouse'])
        self.name = lease
        if r.get('refused'): self.s.play.done(l, 'stopped', r.get('why', '')); self.l = None; return r
        if why := self.why(): self.revoke(why); return no(why)   # it ended while the helper answered
        return r

    def act(self, lease, revision=None, key=None, **more):
        if key is not None: key = WIRED.get(key, key)
        if more.get('kind') != 'up' and (why := self.why() or ('' if lease == self.name else 'That lease is over.')): return dict(refused='over', why=why)
        if more.get('kind') != 'up' and self.hush: return dict(refused='stale', why='The person is saying something.')   # until it is clear whether it means stop: a few thousandths of a second
        if more.get('kind') != 'up' and key in ((self.l or {}).get('theirs') or ()): return dict(refused='key', why='This stays with you.')
        if more.get('kind') != 'up' and self.only and key not in self.only: return dict(refused='key', why='In this question of the story only the arrows and Return are pressed.')
        kind, play = more.get('kind'), self.s.play; goes = kind in ('down', 'pulse', 'button')
        spent = 'anew' in play.used
        if goes and (no := self.s.anew.stands(key)): return no
        was = goes and play.goes(key, self.s.wire.now())
        r = self.s.ask('act', lease=lease, revision=(self.l or {}).get('revision', 0), key=key, halt=None if kind == 'up' else lambda: bool(self.why()), **more)   # looked at once more in the moment in which it goes out
        if goes: play.went(key, was, r)
        if goes and not spent and r.get('refused') not in (None, 'lost'): play.unused()   # it did not go out, so the one time that was asked for is still there; after a lost helper nobody knows
        if goes and not r.get('refused'): self.s.anew.went(key, kind, r.get('sent_ns') or self.s.wire.now())
        elif kind == 'up' and not r.get('refused'): play.came(dict(keys=[key], done_ns=r.get('sent_ns')), False)
        self.pressed += kind in ('down', 'pulse', 'button', 'move', 'point', 'wheel') and not r.get('refused'); return r

    def choice(self, question, answers):
        """A question of the story: dict(answer=its place in the list) if the person named it beforehand, else dict(refused, why), and then it is theirs. After a yes only the keys of a menu go out until this skill is over."""
        if why := self.why(): return dict(refused='over', why=why)
        try:
            if bad := WISH['touches'](' . '.join([str(question), *map(str, answers)])): self.s.play.refuse('This question is not only about the story (%s), so it is yours.' % listed([ASKED[b] for b in bad]))
            n = self.s.play.choice(question, answers)
        except (self.s.G['Refused'], TypeError) as e: return dict(refused='choice', why=str(e))
        self.only = ('up', 'down', 'return'); return dict(answer=n)

    def neutral(self): r = self.s.ask('neutral'); self.s.play.came(r); return r

    def revoke(self, why='done'):
        r = self.s.ask('revoke', why=clean(why, 80) or 'done'); self.s.loosed.set(); self.s.play.came(r); l, self.l = self.l, None
        if l: self.s.play.done(l, 'stopped', why)
        return r


class Session:
    """One message about a game, from the first look for its window to the end. go() runs on a thread of its own; let() can be called from any thread at any moment."""
    def __init__(self, room, run, wish, tell):
        a = room.agent; self.room, self.run, self.wish, self.tell, self.stop, self.hold, self.G = room, run, wish, tell, a.stopping, a.holding, room.G
        self.gate = self.G['Gate'](self.stop, None, run['id'], self.hold, 1, 60, engine='Game')   # only for the questions of the message: it permits nothing
        self.play = self.G['Play'](self.stop, a.journal, run['id'], room.clock, wall=room.wall); self.yes, self.at, self.loosed = False, 0, threading.Event()   # yes: the card was accepted; at: how often the task had been paused then
        self.hand = Hand(self); self.anew = Anew(self, bool(wish.get('again'))); self.way = self.player = self.wire = self.target = self.cause = None; self.over, self.ended, self.lock, self.playing, self.question = threading.Event(), threading.Event(), threading.Lock(), False, ''

    # ---- the end, from anywhere
    def let(self, cause, why=''):
        """The controls are the person's, now. cause: mine, wait, stop, or how the helper ended it. The keys come up beside it: it waits for that for a moment, never for longer, and not at all where the answer of the helper is read."""
        why = why or WORDS.get(cause, 'It is over.'); self.hand.dead = self.hand.dead or why   # first, and without a lock: from here on nothing is pressed
        with self.lock:
            if self.cause or self.ended.is_set(): return False
            self.cause = cause, why
        self.loosed.clear(); self.over.set()
        if w := self.run.get('waiting'): self.room.agent.decide(w['ask'], False)
        threading.Thread(target=self.loose, args=(cause, why), daemon=True, name='game-let').start()
        if threading.current_thread().name != 'game-read': self.loosed.wait(.02)   # what was on its way to the helper in this moment has come up again too
        return True

    def loose(self, cause, why):
        """Not on the thread that reads what the helper says: letting go asks it for an answer."""
        self.hand.revoke(why)
        if self.wire and not self.playing: self.wire.close()   # nothing was begun, so nobody is waited for, also not for a helper that is still being started
        if p := self.plays():
            try: (p.stop if cause == 'stop' else p.mine)(why)
            except Exception: traceback.print_exc()
        self.play.end(why)

    def plays(self): return self.player if self.way and self.way.s is self else None   # not one that went on under a later yes

    def told(self, e):
        """An event of the helper, on the thread that reads: quick, and nothing is asked here."""
        name = e.get('event')
        if name == 'frozen' and self.playing: threading.Thread(target=self.blind, daemon=True, name='game-blind').start()
        if name in ('stop', 'lost'): return self.let(name, AWAY[name])
        if name in ('slept', 'gone') and self.yes or name == 'front' and not e.get('is', True) and self.playing: return self.let(name, AWAY[name])
        if name == 'taken' and self.playing: return self.let(name, AWAY[name] % ('the mouse' if e.get('by') == 'mouse' else clean(e.get('name') or 'a key', 30)))
        if name == 'released':
            self.play.came(e, bool(e.get('over'))); why = e.get('why')
            if e.get('over') and why not in ('revoke', 'closed') and self.yes: return self.let(why, 'You took the controls.' if why == 'taken' else AWAY.get(why, 'The helper let go: %s.' % clean(why, 40)))   # DENBOX did not ask for this end, so it is one for DENBOX too
        if p := self.plays(): threading.Thread(target=self.pass_on, args=(p, name, {k: v for k, v in e.items() if k != 'event'}), daemon=True).start()

    def blind(self):
        """The pictures stopped. If none comes for some seconds, nobody plays any more, and it is said so at once instead of when the time is over."""
        see = lambda: (self.wire.frame() or (0,))[0]; was = see()
        if not self.ended.wait(BLIND) and see() == was: self.let('blind', 'The pictures of the game stopped coming, so I let go of everything.')

    @staticmethod
    def pass_on(p, name, more):
        try: p.told(name, **more)
        except Exception: traceback.print_exc()

    def watch(self):
        """Beside the player: Stop, a pause and the agreed time end it, also when the player hangs."""
        while not self.ended.wait(.05):
            w = self.run.get('waiting')
            if self.cause and w: self.room.agent.decide(w['ask'], False)   # a question that came up in the moment of the end
            elif self.cause: continue
            else: self.ends()

    def ends(self):
        """What the person or the clock ended. Asked beside the player, and once more when the player is done."""
        if self.stop.is_set(): self.let('stop', 'You pressed Stop.')
        elif self.yes and self.paused(): self.let('wait')
        elif self.yes and (why := self.late()): self.let('slept' if 'asleep' in why else 'time', why)

    def paused(self): return self.hold.is_set() or self.yes and getattr(self.hold, 'n', 0) != self.at   # also one that is over again

    def late(self):
        """Why the yes is not good any more: its time, or sleep in between."""
        if self.play.scope: return self.play.why()
        room, since = self.room, getattr(self, 'since', None)   # only looking: there is no permission with a clock of its own
        return '' if since is None else 'The computer was asleep, so a new yes is needed.' if room.wall() - room.clock() - since[1] > self.G['SLEPT'] else 'The time that you allowed is over.' if room.clock() - since[0] > self.minutes * 60 else ''

    # ---- the helper
    def ask(self, what, /, **more):
        """One question to the helper. One that is gone is an answer too: then nothing is pressed, and its second process lets go."""
        L = self.room.wires
        try: return getattr(self.wire, what)(**more) if self.wire else dict(refused='over', why=AWAY['lost'])
        except L['Unsent']: return dict(refused='over', why=self.cause[1] if self.cause else AWAY['lost'])
        except L['Lost'] as e: why = AWAY['lost'] if self.yes else str(e); self.let('lost', why); return dict(refused='lost', why=why)
        except ValueError as e: return dict(refused='form', why='The helper does not take this: %s' % clean(e, 200))

    def begin(self):
        """The first question starts the helper, which can take a while. Whoever ends the session meanwhile does not wait for that."""
        box = []; t = threading.Thread(target=lambda: box.append(self.ask('status')), daemon=True, name='game-start'); t.start()
        while t.is_alive() and not self.over.is_set() and not self.stop.is_set(): t.join(.02)
        self.early(); return box[0]

    def here(self):
        """The window of the yes, as the helper sees it now."""
        t = self.target; w = self.ask('windows')
        return next((dict(window=x['window'], pid=x['pid'], started=x['started'], app=t['app'] if (clean(x['app']) or clean(x['title'])) == t['app'] else x['app']) for x in w if x['window'] == t['window']), None) if isinstance(w, list) else None

    # ---- what the message shows
    def show(self, doing='', **more):
        g = self.run['chat']['game']; new = dict(g, **more); doing = clean(doing, 140) or self.run['status']
        if new == g and doing == self.run['status']: return
        self.run['chat'] = dict(self.run['chat'], game=new); self.run['status'] = doing; self.room.agent.push(self.run)

    def put(self, kind, **shown):
        """One question in the message."""
        self.early(); r = self.room.turns.put(self.run, self.gate, kind, shown); self.early(); return r

    def early(self):
        """Raises if the person ended it before anything began."""
        if self.cause or self.stop.is_set(): raise Over('cancelled', (self.cause or ('', 'You pressed Stop.'))[1] + ' Nothing was pressed in a game.') if (self.cause or ('',))[0] != 'lost' else Over('blocked', self.cause[1] + ' Nothing was pressed in a game.')

    # ---- the way to the yes
    def allowed(self):
        """What macOS has to allow. Its own question comes only after the person pressed for it here."""
        asked = set()
        while True:
            v = self.begin()
            if v.get('refused'): raise Over('blocked', v['why'])
            need = [k for k in (('screen',) if self.wish['kind'] in ('coach', 'watch') else ('screen', 'access', 'listen')) if not v.get(k)]
            if not need: return
            what = need[0]; name = dict(screen='Screen Recording, to see the window of the game', access='Accessibility, to press keys in it', listen='Input Monitoring, to notice at once when you press a key yourself')[what]
            r = self.put('chatyours', title='macOS has to allow DENBOX Game first', note='It needs %s. Only you can allow it, in System Settings. I look at no other window.' % name, yes='Look again' if what in asked else 'Ask macOS', no='Not now')
            if not r or not r[0]: raise Over('cancelled', 'Nothing was pressed in a game.')
            if what in asked: self.wire.restart()   # macOS gives some of these only to a program that starts anew
            else: asked.add(what); self.ask('permit', what=what)

    def find(self):
        """The window. One that was not named is never taken in place of the one that was: then the person is asked, and the card says so."""
        said = self.wish['title']; flat = WISH['flat']
        while True:
            seen = self.ask('windows')
            if not isinstance(seen, list): raise Over('blocked', seen.get('why', 'The open windows could not be listed.'))
            seen = [w for w in seen if (w['app'].strip() or w['title'].strip()) and not self.room.wires['other'](w['bundle'], w['app'], w['game']) and not self.room.barred(w['bundle'], w['app'], w['game'])]   # no mail, no office, no chat, whatever its title says
            fits = lambda w: said and any(re.search(r'(?<!\w)%s(?!\w)' % re.escape(flat(said)), flat(w[k])) for k in (('app', 'title') if w['game'] else ('app',)))   # the title of a window that is no game proves nothing
            near = [w for w in seen if fits(w)]
            if len(near) == 1: return near[0]
            some = sorted(near or seen, key=lambda w: (not w['full'], w['minimised']))[:8]; names = {}
            for w in some: n = clean(w['app'], 60) + (' — ' + clean(w['title'], 60) if clean(w['title']) not in ('', clean(w['app'])) else ''); names[n if n not in names else '%s (%d)' % (n, len(names) + 1)] = w
            left = not near and self.room.left(said)   # it is open, and why its window is not in the list
            r = self.put('chatgame', title='Which window is the game?' if some and (near or not said) else left[0] if left else 'I see no open window of “%s”' % said if said else 'I see no open window of a game', note=('' if not said or near else left[1] + ('If the game is one of these, choose it. ' if some else '') if left else 'Open it yourself, then press Look again. I start no game. ' + ('If it is one of these, choose it. ' if some else '')) + 'I look at nothing in a window before you choose it.', choices=[*names], again='Look again', no='Not now')
            if not r or not r[0]: raise Over('cancelled', 'Nothing was pressed in a game.')
            if r[2] in names: return names[r[2]]

    def card(self, w, make):
        """What the yes is for: (the scope or None, what the card shows)."""
        x, looks = self.wish, self.wish['kind'] in ('coach', 'watch'); never = lambda m: said(clean(m, 2000)).rstrip('.'); app = clean(w['app']) or clean(w['title']); title = clean(w['title']); flat = WISH['flat']; own = [AXES[a] for a in x['theirs']]; flags, said = [], lambda t: t if len(t) <= 300 else t[:299] + '…'
        minutes = min(MOST, x['minutes'] or MINUTES); tries = min(x['tries'] or TRIES, 6); goal = clean(x['goal'] or '', 200)
        if x['title'] and flat(x['title']) not in (flat(app), flat(title)): flags.append('You said “%s”. This window says “%s”.' % (x['title'], title or app))
        if not w['game']: flags.insert(0, '“%s” does not say that it is a game. If it is the one you mean, tick its name below.' % app)
        if x['tries'] and x['tries'] > tries: flags.append('You said %d tries. I try the same place %d times at most.' % (x['tries'], tries))
        if x['end'] and (why := (getattr(make, 'checks', None) or unseen)(x['end'], x['ends_at'] or 'result')): flags.append(clean(why, 300))
        if x['must_not']: flags.append('I cannot check this in the picture: %s. The AI model is told, and you see what it does.' % '; '.join('“%s”' % never(m) for m in x['must_not']))
        if x.get('also'): flags.append('You also said: %s. I cannot check that in the picture. The AI model is told.' % '; '.join('“%s”' % never(m) for m in x['also']))
        if x.get('vague'): flags.append('You said %s. That names no answer of its own, so I ask you at each question of the story.' % '; '.join('“%s”' % never(m) for m in x['vague']))
        if x['saves'] == 'asked': flags.append('You asked me to save. I don’t do that: save it yourself when you have the controls again.')
        if x['minutes'] and x['minutes'] > MOST: flags.append('You said %d minutes. One yes is good for %d at most. After that I ask you again.' % (x['minutes'], MOST))
        if x['start']: flags.append('You named %s. I load no save: open the right one yourself before you say yes.' % x['start'].replace('my ', 'your ', 1))
        if x['first'] == 'watch' and 'watch' not in getattr(make, 'firsts', ()): flags.append('I cannot watch you first and learn from it yet. I would begin at once, in my own way.')
        if x['cue'] and 'coach' not in make.modes: flags.append('I cannot call out the moment for %s yet.' % listed([AXES[a] for a in x['cue']]))
        rows = [['Game', app + (', window “%s”' % title if title and title != app else '')], ['What I do', ('I only look, and tell you what I see. ' if looks else '') + (goal[:1].upper() + goal[1:] if goal else 'Help you with what is on the screen' if looks else 'This part: ' + x['end'] if x['kind'] == 'part' and x['end'] else 'Play on from where the game is now')],
                ['Where I stop', '%s, or when the time is over' % (clean(x['end'], 200)[:1].upper() + clean(x['end'], 200)[1:] if x['end'] else ENDS[x['ends_at'] or 'result'])]]
        if x['must_not']: rows.append(['What I don’t do', '; '.join(map(never, x['must_not']))])
        rows += [['Keys, at most', 'None' if looks else KEYS_SAID + '. No mouse'], ['Stays with you', '; '.join(filter(None, (listed(own).capitalize(), 'All other decisions of the story' if x.get('named') else 'Decisions of the story')))], ['How long', '%d minute%s at most' % (minutes, 's' * (minutes != 1))]]
        if x.get('named'): rows.append(['If the story asks', '; '.join((clean(n['about'], 200) and 'About %s: ' % clean(n['about'], 200)) + '“%s”' % clean(n['answer'], 200) for n in x['named']) + '. Each of these once, for that question only'])
        if x.get('anew') and not looks: rows.append(['Beginning again', 'You asked for it. I do it once at most, and what was reached there can be lost'])
        rows.append(['Never', NEVER + (' that you did not name' if x.get('named') else '')])
        if not looks: rows += [['Tries', '%d at the same place' % tries if tries > 1 else 'One'], ['Saves', 'I save nothing and load nothing%s. The game can save by itself' % ('' if x.get('anew') else ', and I begin no game or level again') + (', and I cannot prevent that' if x['saves'] == 'no' else ', as it always does')]]
        if x['spoilers'] is False or x['hints'] is False or x['web'] is False: rows.append(['Your limits', listed([w for w, on in (('no spoilers', x['spoilers'] is False), ('no walkthrough or hints', x['hints'] is False), ('nothing from the web', x['web'] is False)) if on]).capitalize()])
        scope = None if looks else self.G['Play'].plan(self.target, USUAL, long_keys=USUAL, kept=WISH['told'](x), ends_at=x['ends_at'] or 'result', words=clean(x['shows'], 80), named=[dict(about=clean(n['about'], 200), answer=clean(n['answer'], 200)) for n in x.get('named') or ()], anew=bool(x.get('anew')), skills=make.skills, minutes=minutes, tries=tries, saves='no' if x['saves'] == 'no' else 'game itself')
        shown = dict(title='Shall I look at this game?' if looks else 'Shall I play this part?', rows=rows, flags=flags, note='The pictures stay on this computer and are not kept. ' + ('' if looks else 'Press any key yourself%s, or press Control-Option-Command-Period: you have the controls at once.' % (', say “stop” if you switched listening on' if self.room.hears() else '')), yes='Yes, look at it' if looks else 'Yes, play', no='Not now', hears=bool(self.room.hears()) and not looks, names='' if w['game'] else app)
        return scope, dict(shown, digest=self.G['Play'].mark(dict(scope=scope, rows=rows, flags=flags)))

    def front(self):
        """Waits until the person has clicked into the game: DENBOX brings no window to the front."""
        t, end = self.target, time.monotonic() + FRONT
        while True:
            v = self.ask('bind', window=t['window'], pid=t['pid'], started=t['started'])
            if v.get('refused'): raise Over('blocked', v['why'])
            if v['front']: return
            if time.monotonic() > end: raise Over('blocked', 'The game did not come to the front, so I did not start. Nothing was pressed.')
            self.show('Click into the game, and I start', state='front')
            self.over.wait(.25); self.early()

    # ---- all of it
    def session(self):
        make, x = self.room.player(), self.wish; looks = x['kind'] in ('coach', 'watch')
        if make is None: raise Over('blocked', 'This copy of DENBOX AI has no part that plays games yet.')
        if looks and x['kind'] not in make.modes: raise Over('blocked', 'I cannot follow your game on the screen yet. Tell me what you see, and I help you with words.')
        self.wire = self.room.wire(self.told)
        if self.wire is None: raise Over('blocked', 'This copy of DENBOX AI has no helper for games, so I cannot see or press anything in one.')
        self.show('Looking for the window of the game', state='asking'); self.allowed(); w = self.find(); app = clean(w['app']) or clean(w['title'])
        if g := WISH['which'](w['app'] + ' ' + w['title']): raise Over('blocked', GTA[g])
        if g := WISH['online'](w['app']) or WISH['online'](w['title']): raise Over('blocked', self.room.apart(['online'], g))
        self.target = dict(window=w['window'], pid=w['pid'], started=w['started'], app=app); v = self.ask('bind', window=w['window'], pid=w['pid'], started=w['started'])
        if v.get('refused'): raise Over('blocked', v['why'])
        scope, shown = self.card(w, make); r = self.put('chatplay', **shown)
        if r and r[0] and shown['names'] and r[2] == shown['digest']: raise Over('cancelled', 'You did not tick that “%s” is the game. Nothing was pressed in it.' % shown['names'])
        if not r or not r[0] or r[1] or r[2] != shown['digest'] + ('|' + shown['names'] if shown['names'] else ''): raise Over('cancelled', 'You did not want it. Nothing was pressed in the game.')
        if scope: self.play.allow(scope, self.G['Play'].mark(scope))
        room = self.room; self.minutes = min(MOST, x['minutes'] or MINUTES); self.since = room.clock(), room.wall() - room.clock(); self.at, self.yes = getattr(self.hold, 'n', 0), True
        self.show('Click into the game, and I start', app=app, state='front'); self.front(); v = self.ask('watch', fps=30, w=320, h=200)
        if v.get('refused'): raise Over('blocked', v['why'])
        goal = clean(x.get('first_said') or x['said'], 2000); stop = clean(x['end'] or '', 200)   # all of it: a limit that no rule here knows still reaches the player
        task = dict(goal=goal, end=stop, first=x['first'] or '', ends_at=x['ends_at'] or 'result', must_not=x['must_not'], theirs=WISH['told'](x), choices='ask', **({'named': [dict(n) for n in x['named']]} if x.get('named') else {}), spoilers=bool(x['spoilers']), web=x['web'] is not False, hints=x['hints'] is not False, tries=min(x['tries'] or TRIES, 6), minutes=self.minutes, mode=x['kind'] if looks else 'play')
        self.began = time.monotonic(); self.until = self.began + task['minutes'] * 60; p = self.goes_on(task) or self.new(make, task, app)
        self.player = p; self.playing = True; self.show('Looking at the game' if looks else 'Playing', state='playing', minutes=task['minutes'], keys=not looks)
        if self.cause: self.loose(*self.cause)   # it ended while the player was being made
        out = []; w = threading.Thread(target=self.runs, args=(p, out), daemon=True, name='game-player'); w.start()
        while w.is_alive() and not self.over.is_set(): w.join(.1)
        w.join(4)   # after the end: a player that hangs has no key any more, and the message does not wait for it
        self.ends(); rec = out[0] if out else None
        story = not self.cause and bool(getattr(p, 'choice', False)); stuck = getattr(p, 'idle', 0) and p.now() - p.idle > 8_000_000_000   # stuck: it stood there for some time and saw nothing that it could do. What it takes this game for may be wrong, so a new player looks again
        if isinstance(rec, dict) and hasattr(p, 'again') and not w.is_alive() and (story or not stuck) and not rec.get('ignored') and (rec.get('outcome') == 'handed_back' and not self.cause or self.cause and self.cause[0] in BACK and rec.get('outcome') in ('handed_back', 'cancelled', 'blocked')): room.kept = dict(player=p, way=self.way, target=self.target, task=task, at=room.clock(), story=story, began=self.anew.began)
        return rec if out else dict(outcome='blocked', why='The part that plays did not answer any more.')

    def new(self, make, task, app):
        w = self.way = Way(self); return make(w.source, w.hand, task, app, '', tell=w.tell, show=w.says, leave=self.leave, journal=w.journal, asks=w.asks)

    def goes_on(self, task):
        """The player of the message before, or None. A new one would have to find out again which game this is and which keys it has, from a menu over the running game, and that often fails. So after an end by the person, by the time or for a decision of the story, and a new yes for the same window of the same program, the same player goes on. It keeps what it knows of the game. What it held or was allowed is over, and the task is the one of the new yes.
        Only at a decision of the story, for the same task and soon after, does it also go on from the same place. In every other case the person may have played on, and it has to look where it is."""
        k, self.room.kept = self.room.kept, None
        if not k or k['target'] != self.target: return None
        p, self.way = k['player'], k['way']; self.way.s = self; self.anew.began = k['began']
        if k['story'] and k['task'] == task and self.room.clock() - k['at'] <= 180: p.again(self.leave)
        else: p.again(self.leave, task=p.asked(task) if hasattr(p, 'asked') else task, place=False)
        p.began = p.now(); return p   # the agreed time begins anew with the yes

    @staticmethod
    def runs(p, out):
        try: out.append(p.run())
        except Exception: traceback.print_exc(); out.append(dict(outcome='failed', why='Something in the part that plays went wrong.'))

    def says(self, text='', **more):
        if text and self.wish['talk'] != 'quiet' and not self.cause: self.show(says=clean(text, 240) + ' (not checked)')   # a sentence of the model or of the player; what is proved is said at the end

    def asks(self, question): self.question = clean(question, 300)

    def leave(self, keys=(), long=(), theirs=(), **more):
        if self.wish['kind'] in ('coach', 'watch'): return 'Here I only look.'
        return self.hand.take(keys, long, theirs)

    def noted(self, event='', name='', how='', why='', obstacle='', **more):
        """The begin and the end of each skill, for the record and for the tries at each place. What the card did not name, or what cannot be written down, ends the session: then nothing more is pressed."""
        l = self.hand.l
        try:
            if event == 'skill': self.show('Playing: ' + self.room.player().skills.get(name, name)); l and self.play.part(l, name, clean(obstacle, 80))
            elif event == 'end': self.hand.only = None
            if event == 'end' and how == 'failed' and obstacle and why in ('died', 'the board was lost'): self.play.lost(clean(obstacle, 80))
            if event == 'end' and l: self.play.parted(l, {'failed': 'failed', 'stopped': 'stopped'}.get(how, 'unknown'), '%s %s' % (how, why), passed=how == 'done')
        except self.G['Refused'] as e: self.let('tries' if self.play.spent(name, clean(obstacle, 80)) or 'was lost' in str(e) else 'refused', str(e))

    def go(self):
        rec = None; turn = sys.getswitchinterval(); sys.setswitchinterval(QUICK); threading.Thread(target=self.watch, daemon=True, name='game-watch').start()
        try: rec = self.session()
        except Over as e: rec = dict(outcome=e.outcome, why=e.why)
        except self.room.wires['Lost'] as e: rec = dict(outcome='blocked', why=str(e))
        except self.G['Refused'] as e: rec = dict(outcome='blocked', why=str(e))
        except Exception: traceback.print_exc(); rec = dict(outcome='failed', why='Something in DENBOX went wrong.')
        finally:
            self.hand.dead = self.hand.dead or 'The session is over.'; self.ended.set(); self.over.set()
            if self.wire:
                self.hand.revoke('the session is over'); self.wire.close()
            self.play.end('The session is over: %s.' % (rec or {}).get('outcome', 'failed')); sys.setswitchinterval(turn)
        if self.cause and not self.playing: rec = dict(outcome='blocked' if self.cause[0] == 'lost' else 'cancelled', why=self.cause[1] + ' Nothing was pressed in a game.')
        return self.result(rec if isinstance(rec, dict) else dict(outcome='failed', why='The part that plays gave no result.'))

    def result(self, rec):
        """What is said about it: (the answer, what the page draws, the state). Nothing is called done that has no evidence."""
        out, why, played, x = rec.get('outcome'), clean(rec.get('why') or '', 600), self.playing, self.wish; cause = self.cause
        if played and out in ('blocked', 'failed', 'handed_back') and 'not_seen' not in rec:   # a record that keeps what was not seen apart says in `why` why it ended; of another one only the notes of the player do
            why = clean(getattr(self.player, 'why_not', '') or next((t.get('why', '') for t in reversed(getattr(self.player, 'trace', ())) if t.get('what') == 'let go'), ''), 300) or (why if not hasattr(self.player, 'trace') else '')
        ev = rec.get('evidence') or []; good = self.play.proved(ev); mark = good and [e['kind'] for e in ev] == ['text']; at = (self.play.scope or {}).get('ends_at'); early = out == 'completed' and at == 'checkpoint' and self.play.proved(ev, over=True)   # early: the game was over before the checkpoint was seen
        good = early or out == 'completed' and good and not mark and at != 'checkpoint' or out == 'checkpoint_reached' and good and (mark or at == 'checkpoint') or out == 'partially_completed' and isinstance(ev, list) and bool(ev) and all(isinstance(e, dict) and e.get('kind') in ('checkpoint', 'objective') and str(e.get('ref') or '').strip() for e in ev)
        if out not in SAID or out in ('completed', 'checkpoint_reached', 'partially_completed') and not good: out, why = 'unknown', 'The game showed nothing that proves it.'
        seen = [SEEN.get(e['kind'], '') + s if '“' in s or e['kind'] in SEEN else '“%s”' % s for e in ev if (s := clean(e.get('value', ''), 90))] if good else []; seen = [s for n, s in enumerate(seen) if not any(s in t for t in seen[:n])]; whole = good and (early or at in ('result', 'solved')) and not mark and rec.get('mission_complete') is True
        if played and cause and out not in ('completed', 'checkpoint_reached'):
            points = out == 'partially_completed'; out, why = {'stop': 'cancelled', 'time': 'partially_completed' if points else 'blocked', 'tries': 'failed', 'taken': 'handed_back', 'mine': 'handed_back', 'wait': 'handed_back', 'anew': 'handed_back', 'front': 'handed_back'}.get(cause[0], 'blocked'), cause[1]
        deaf = played and not cause and out == 'blocked' and rec.get('ignored') is True and self.hand.pressed > 0   # keys went out, and nothing in the picture ever answered one
        if deaf: why = IGNORED
        label = SAID[out] if played else 'Not started'; lines = [SAID[out] + ('.' if out != 'unknown' else ' or not.')]
        if not played: lines[0] = why or 'I did not start.'
        elif deaf: lines[0] = '%s I pressed a few, nothing in the picture answered, and I stopped. I know no other way into it, so play this one yourself. I can still help you with words.' % IGNORED
        elif self.question and out == 'handed_back': lines[0] = SAID[out] + '. I need you for this: ' + self.question
        elif out == 'completed': lines[0] = 'Done: %s.' % (clean(x['goal'], 200).rstrip('.') or 'this part') if x['goal'] else 'Done.'
        if played and early: lines[0] = (why[:1].upper() + why[1:] or 'The game is over. I did not see the checkpoint').rstrip('.') + '.'
        elif why and played and not deaf and not (out == 'failed' and rec.get('tries')): lines[0] += ' ' + why[:1].upper() + why[1:] + ('' if why[-1] in '.!?”' else '.')
        if seen: lines.append('What I saw in the game: %s.' % '; '.join(seen[:3]))
        if out in ('completed', 'checkpoint_reached') and not whole: lines.append('I did not see that the whole mission is finished.')
        if played and out == 'failed' and rec.get('tries'): lines.append('What went wrong: ' + '; '.join((clean(t.get('last', ''), 80) or 'not known') + ('' if not (n := self.play.tried.get(clean(t.get('obstacle') or '', 80))) else ', tried %d time%s' % (n, 's' * (n != 1))) for t in rec['tries'][-3:] if isinstance(t, dict)) + '.')   # how often: as it was counted here
        saved = 'seen' if rec.get('saved') == 'seen' else 'unknown'
        if played and self.hand.pressed: lines.append('The game showed that it saved.' if saved == 'seen' else 'I did not see whether the game saved, so check that before you close it.')
        if self.play.down: lines.append('A key could still be down: %s. Press it once yourself.' % listed(self.play.down))
        learned = []
        try: learned = [clean(self.player.know.tell(s['id']), 200) for s in self.player.know.look()[1] if s.get('status') != 'retired'][-5:]
        except Exception: pass   # a player without a memory
        game = dict(outcome=out, label=label, app=(self.target or {}).get('app', ''), saved=saved if played else '', learned=learned, again=played and out != 'completed' and not deaf, looks=x['kind'] in ('coach', 'watch'), played=played, seconds=round(time.monotonic() - self.began) if played else 0)
        return '\n\n'.join(lines), game, 'stopped' if out == 'cancelled' else 'failed' if out == 'failed' else 'done'


class Games:
    """wire(told): a connection to the helper, or None if this copy has none. player(): see player() above. turns: turnroom.py, which draws the questions. hears(): whether this computer can write down speech by itself. quiet(): the game is over, so nothing listens any more. names(): ([the games that are installed], [the other programs that are open]). playing(): the games that are open now. barred(bundle, name, game): why DENBOX leaves that program alone, or ''. wall(): the clock on the wall, which goes on while the computer sleeps."""
    def __init__(self, agent, turns, G, wires, wire, names=lambda: ([], []), player=None, model=None, clock=time.monotonic, now=None, hears=lambda: False, quiet=lambda: None, playing=lambda: [], barred=lambda bundle, name, game=False: '', wall=time.time):
        self.hears, self.quiet, self.playing, self.barred, self.wall = hears, quiet, playing, barred, wall; self.agent, self.turns, self.G, self.wires, self.wire, self.names, self.model, self.clock, self.now = agent, turns, G, wires, wire, names, model, clock, now; self.live = self.kept = None; self.made = []; self.maker = player; self.others = []; turns.games = self

    def player(self):
        if not self.made: self.made.append((self.maker or player)())
        return self.made[0]

    # ---- before anything else looks at a message
    def before(self, room):
        """What was asked of the game that was played last in this chat, or None."""
        row = self.agent.db.execute('select kind,stats from turns where room=? and active=1 and response is not null order by slot desc limit 1', (room,)).fetchone()
        try: v = json.loads(row[1]) if row and row[0] == 'agent' else {}
        except (ValueError, TypeError): v = {}
        return self.asked(v.get('run')) if isinstance(v, dict) and v.get('mode') == MODE else None

    @staticmethod
    def asked(run):
        """What was asked in the game message with this number, or None."""
        try: v = json.loads((P('checkpoints') / str(int(run)) / STATE).read_text(encoding='utf-8')) if run else None
        except (OSError, ValueError, TypeError): return None
        return v['wish'] if isinstance(v, dict) and v.get('v') == 1 and isinstance(v.get('wish'), dict) and {'kind', 'title', 'theirs', 'end', 'talk', 'asks', 'shows'} <= set(v['wish']) else None

    def wish(self, text, room):
        """What a finished message wants of a game, if DENBOX has to do something for it: play, a part of it, share, coach or watch. None: any other message, also one that asks something about a game or wants one made."""
        text = str(text).strip()
        if not text or len(text) > WISH['LONGEST'] or not WISH['maybe'](text): return None
        have, there = self.names(); self.others = [*there]; w = WISH['read'](text, have, self.before(room), self.now() if self.now else None, there, self.playing())
        if not w or w['kind'] not in WISH['STARTS']: return None
        if w['kind'] in ('coach', 'watch') and WISH['which'](w['title']) or w['kind'] == 'coach' and not w['cue'] and not ON_SCREEN.search(WISH['flat'](text)) and 'coach' not in getattr(self.player(), 'modes', ()): return None   # with words that is an ordinary answer, and no screen is looked at
        return w

    # ---- beside everything else that a message can want (intent.py)
    def situation(self, room, text='', no='', slot=None):
        """What there is about games in this chat, in the form of intent.py: dict(open, shown, last, can, hints, sure, refused, ids). no: why no game may be played now, or ''. ids: what stands behind each id, for meant().
        open: the game that runs, or one that was given back, which goes on only after a new yes. shown: the games that are open on this computer and that DENBOX may play. can: only if one of these is there; else refused says why. sure: the words alone ask for it. Somebody who says that they do a part themselves gets no way to a game from here: that only ever ends one."""
        out = dict(open=[], shown=[], last=None, can=[], hints=[], sure='', refused={'play': no} if no else {}, ids={}); s = self.live; age = -1; mine = WISH['yields'](text)
        if self.on(): i = 'game:%d' % s.run['id']; out['ids'][i] = dict(kind='game', run=s.run['id'], on=True); out['open'].append(dict(id=i, kind='game', way='play', name=(s.target or {}).get('app') or s.wish['title'] or 'the game', age=0, waits=bool(s.run.get('waiting')), state='', outside=True, words=[['Take over', 'cancel'], ['Stop', 'cancel'], ['Not now', 'cancel']]))
        if mine or not self.player(): return out
        for kind, stats in self.agent.db.execute('select kind,stats from turns where room=? and active=1 and response is not null' + (' and slot<?' if slot is not None else '') + ' order by slot desc limit 12', (room, *([slot] if slot is not None else []))).fetchall():
            try: v = json.loads(stats) if kind == 'agent' else {}
            except (ValueError, TypeError): v = {}
            v = v if isinstance(v, dict) else {}; g, run = v.get('game'), v.get('run'); age += not (isinstance(v.get('chat'), dict) and v['chat'].get('asks')); w = self.asked(run) if isinstance(g, dict) and run else None
            if not w or self.on() and run == s.run['id']: continue
            i = 'game:%d' % run; out['ids'][i] = dict(kind='game', run=run, wish=w); row = dict(id=i, kind='game', way='play', name=clean(g.get('app') or w['title'] or 'the game', 60), age=max(0, age), outside=True, note='learned: ' + clean(g['learned'][-1], 50) if g.get('learned') else '')
            if g.get('again') and not self.on(): out['open'].append(dict(row, state='left', waits=False))
            out['last'] = dict(row, state=dict(completed='confirmed', checkpoint_reached='confirmed', failed='failed', blocked='failed', handed_back='cancelled', cancelled='cancelled').get(g.get('outcome'), 'unknown')); break
        if no: return out
        t = WISH['flat'](text); w = None; apart = lambda n: WISH['which'](n) or WISH['online'](n) or self.barred('none', n, True) or self.wires['other']('', n, True)
        if out['open']: out['can'] = ['play']
        if WISH['maybe'](text): w = self.wish(text, room)
        elif any(WISH[n].search(t) for n in ('GAMEY', 'STUCK', 'STRONG', 'KNOWN')): self.others = [*self.names()[1]]
        else: return out
        may = [n for n in self.playing() if not apart(n)]; here = bool(may or w and w['title'] and any(WISH['flat'](w['title']) in WISH['flat'](n) for n in self.others) and not apart(w['title']))   # one that does not say that it is a game counts if the message calls it one
        if w and (says := self.facts(w)): here, out['refused'] = False, {'play': says}
        elif here or out['open']: out['can'], out['sure'] = ['play'], 'play' if w else ''
        else: out['refused'] = {'play': 'I see no open game that I may play.'}
        if not here: return out if not out['can'] else dict(out, hints=['play'])
        for n in may[:3]: i = 'play:' + n; out['ids'][i] = dict(kind='play', name=n); out['shown'].append(dict(id=i, kind='app', way='play', name=clean(n, 60), note='a game, open', age=0, outside=True))
        return dict(out, hints=['play'])

    def meant(self, text, room, reading, ids):
        """The wish for start(), after intent.py read that the message means a game: dict, or None if it asks for nothing here. It only ever leads to the card. The limits, the stopping point and the named answers come from the words of the person, never from the model that chose the way."""
        r = reading if isinstance(reading, dict) else reading._asdict(); mine = ids.get(r.get('of')) or {}; text = str(text).strip()
        if r.get('way') != 'play' or r.get('force') not in ('prepare', 'go', 'again', 'change') or WISH['yields'](text) or not text or len(text) > WISH['LONGEST']: return None
        have, there = self.names(); self.others = [*there]; now = self.now() if self.now else None; read = lambda t, before=None: WISH['read'](t, have, before, now, there, self.playing()); w = None
        if mine.get('kind') == 'game': before = mine.get('wish') or self.asked(mine.get('run')); w = before and WISH['onward'](text, before, now, loose=True) or before and dict(WISH['onward']('Take over again', before), also=[text])   # what was not understood stands on the card
        else:
            name = mine.get('name') or (self.playing()[0] if len(self.playing()) == 1 else ''); w = self.wish(text, room)
            if not w: w = read('Play “%s” for me. %s' % (name.replace('”', ''), text) if name else 'Play this game for me. ' + text)
            if w and name and not w['title']: w = dict(w, title=name)
        return dict(w, said=text) if w and w['kind'] in WISH['STARTS'] else None

    def left(self, said):
        """(A title, a note) if a program of that name is open and DENBOX leaves it alone, else None. By what was open when the message came."""
        flat = WISH['flat']; name = next((n for n in [*self.playing(), *self.others] if said and re.search(r'(?<!\w)%s(?!\w)' % re.escape(flat(said)), flat(n))), '')
        if not name: return None
        name, why = clean(name, 60), self.barred('none', name, name in self.playing()) or self.wires['other']('', name, name in self.playing())
        return ('I leave “%s” alone' % name, 'It is open, but it counts as a program that I never look at or press keys in%s. If it is a game, I can still help you with words while you play. ' % (': ' + why.strip().rstrip('.') if isinstance(why, str) and why else '')) if why else ('I cannot use a window of “%s”' % name, 'It is open, but macOS names no window of it that I may look at. Bring its window up yourself, then press Look again. ')

    def facts(self, w):
        """What is known without a window, a helper or a model: why this cannot be played here, or ''."""
        if g := WISH['which'](w['title']): return GTA[g]
        if g := WISH['online'](w['title']): return self.apart(['online'], g)
        return self.apart(w['asks']) if w['asks'] else ''

    @staticmethod
    def apart(asks, title=''):
        """What is never done, in plain words, and how to ask for the rest."""
        said = [ASKED[a] for a in ASKED if a in asks]; return ('“%s” is played online with others. ' % title if title else '') + 'I don’t do this in a game: %s. ' % listed(said) + ('I can look things up and help you with words while you play.' if title else 'Nothing was begun. If you want the rest without it, ask me again and leave that out. You do that part yourself.')

    def unbegun(self, w, says):
        """The same as the record of a message, for the page."""
        return dict(mode=MODE, chat=self.drawn(says), game=dict(outcome='', label='Not started', learned=[], again=False, played=False, look=w['title'] if WISH['which'](w['title']) else ''))

    # ---- main thread
    def start(self, turn, wish, env, who):
        """The message `turn` goes on here. Raises Problem, and then nothing has begun."""
        agent, db = self.agent, self.agent.db
        if agent.busy(): raise agent.Problem('The agent is already working. Stop it or wait.')
        run = db.execute("insert into agent_runs(folder,task,mode,state,started,chat) values(?,?,?,'running',?,1)", (MODE, wish['said'][:6000], MODE, time.time())).lastrowid; db.commit()
        agent.stopping.clear(); agent.holding.clear(); agent.env, agent.who = env, who
        this = dict(id=run, root=None, task=wish['said'], mode=MODE, steps=[], saved=[], allowed=set(), status='Thinking', stream='', waiting=None, refused=[], tools={}, skills=[], open={}, turn=turn, chat=dict(phase='', found=[], plan=[], game=dict(state='asking', app='', says='', hears=bool(self.hears()))))
        model = (self.model or self.turns.worker(env))(stop=agent.stopping, tell=lambda says: None, born=agent.born)
        s = self.live = Session(self, this, wish, lambda *a: self.turns.tell(model, *a)); this['hand'] = types.SimpleNamespace(gate=s.gate, where=lambda: '', done=lambda: None, task=wish['said'], halt=lambda: s.let('stop', 'You pressed Stop.'))
        agent.run, agent.proc, agent.last = this, None, None
        db.execute("update turns set kind='agent',partial=null,stats=? where id=?", (json.dumps(dict(run=run, mode=MODE)), turn)); db.execute("update rooms set local='agent' where id=(select room from turns where id=?) and local=''", (turn,)); db.commit()
        threading.Thread(target=self.go, args=(this, s, model), daemon=True, name='game').start()

    def go(self, run, s, model):
        answer, game, state = 'This could not be finished.', dict(outcome='failed', label=SAID['failed'], learned=[], again=False, played=False), 'failed'
        try: answer, game, state = s.go()
        except Exception: traceback.print_exc()
        finally:
            self.live = None
            for end in (self.quiet, model.close):
                try: end()
                except Exception: traceback.print_exc()
        remarks = []
        try: f = P('checkpoints') / str(run['id']) / STATE; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(dict(v=1, wish=s.wish, outcome=game['outcome'], played=s.playing)), encoding='utf-8')
        except (OSError, TypeError, ValueError): remarks.append('The notes of this answer could not be saved, so “take over again” does not work after it. Is the disk full?')
        run['over'], run['stats'] = True, dict(chat=self.drawn(answer, remarks), game=game, model=self.agent.who); run['steps'] = [dict(n=1, name='chat_game', target='', said='', state='done', detail='', game=game['label'])]
        self.agent.emit({'agent': {'ended': (run, answer, state)}})

    @staticmethod
    def drawn(answer, remarks=()): return dict(clauses=[dict(text=p, places=[]) for p in answer.split('\n\n')], places=[], open=[], remarks=list(remarks))

    # ---- while it runs
    def on(self):
        """Whether words can give the controls back: from the first look for the window on, also while the card waits."""
        s = self.live; return bool(s and not s.cause and not s.ended.is_set())

    def said(self, text, half=False):
        """Words of the person while a game message is under way, typed or spoken. True: they gave the controls back, at once. Words that were half heard can do that too, and nothing else."""
        s = self.live
        if not s or s.cause: return False
        s.hand.hush = True; first = threading.Timer(SOON, s.hand.neutral); first.daemon = True; first.start()   # letting go does not wait for understanding: if that takes longer, all keys come up first
        try: return bool(WISH['heard'](text, half)) and s.let(WISH['instant'](text) or 'wait')
        finally: first.cancel(); s.hand.hush = False

    def do(self, op, a):
        """The page: Take over, and what was typed while it runs."""
        if op == 'gamesaid': return dict(took=self.said(str(a.get('text') or '')[:2000]))
        s = self.live
        return bool(s and s.let('mine', 'You pressed Take over.'))

    def close(self):
        if s := self.live: s.let('stop', 'DENBOX AI was closed.'); s.hand.revoke('the app closes')
