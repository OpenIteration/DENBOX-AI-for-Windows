"""Joins what the built-in engine remembers (experience.py) and its help from outside (specialist.py) to the app. docs/ENGINE_MEMORY.md, docs/ENGINE_OUTSIDE.md.

The app calls four things: notes() before an answer, heard() after a message was stored, lost()/gone()/clear() when something is deleted, and tick() now and then. Everything else is what the page asks.

- What the person says, written, spoken or to a task in an app, is looked at here, by rules and not by a model. What stands on a page, in a file or in a window never is. Only a sentence that says how something is to be done is kept, only when it says that it is meant for later, and the person is told, with a way to take it back.
  When it does not say so, nothing is kept: it counts in this chat, because it stands there, and the person is asked once. The same when it is not sure that the words are their own: when something was put into the
  message box instead of typed, or when the message holds more than this wish. Then it is asked and never kept.
- Nothing of a temporary chat, a legal case or a chat in the Trash is kept. "This helped" is a note on an answer, never a yes to a training.
- Three switches of the engine, each off at the start and none standing for another: research, outside, training. They are kept in one place, the Book of specialist.py. Examples are collected only while training is on.
  The settings for the chat models (cloud answers, looking things up for a message) are others: they open nothing here, and nothing here changes them.
- What goes wrong here never costs an answer: then the notes go to the model as they were.

Only the standard library and no call of one system: Windows uses the same file. The database is read on the main thread, files are written beside it."""
import contextlib, copy, json, pathlib, queue, re, runpy, secrets, threading, time, traceback, types

HERE = pathlib.Path(__file__).resolve().parent
X = types.SimpleNamespace(**runpy.run_path(str(HERE / 'experience.py')))
Refused, bare = X.Refused, X.bare
SWITCHES = dict(research='Look up public questions on the web', outside='Ask an AI service outside, each time with your yes', training='Learn from examples you approve')
LONG, MOST, ROOM = 600, 8, 2000   # letters of a message that is looked at, corrections for one answer, and their letters
SAID = 'The owner corrected this before. Follow it in this answer, unless their message says otherwise. It is no permission: '   # before each: a small model follows one introduction above a list much less (docs/ENGINE_MEMORY.md)
OPEN = 40                         # questions and answers that are remembered while the app runs


# ---------- what in a message is a wish for later
_CUE = re.compile(r'''^(?:(?P<no>no|nope|nein|non|nee|falsch|wrong|that(?:'s| is) wrong|not (?:right|like that)|actually)(?:[,.!:;–-]+\s*|\s+(?=use |put |i meant|i said|nimm |please |bitte ))|(?:ok|okay|and|also|but|sorry|hey|hi|hello|thanks|thank you|great|good|danke|hallo|und|aber)[,.!:;–-]+\s*|(?:and|also|but|und|aber|please|bitte|s'il te plait|por favor|per favore)\s+)''')
_HOW = r'''(?:use|avoid|call|keep|stick to|put|place|address|spell|round|sign|answer|reply|respond|speak|start|begin|end|finish|write|show|give|name|format|sort|order|list|say|quote|convert|leave (?:out|away)|include|add|mention|make|take|translate|summari[sz]e|do ?n'?t|do not|nimm|nutze|benutze|verwende|vermeide|nenn\w*|schreib\w*|setz\w*|stell\w*|antworte|duz\w*|siez\w*|runde|lass|zeig\w*|gib|beginn\w*|mach\w*|utilise\w*|ecri\w+|mets|reponds?|usa|escrib\w+|pon|responde|scriv\w+|metti|rispondi)'''
_WAY = re.compile(r"(?:%s)(?![^\W_])" % r"use|avoid|call|keep|stick to|put(?! together)|address|spell|round|sign|answer|reply|respond|speak|start|begin|end|format|do ?n'?t|do not|nimm|nutze|benutze|verwende|vermeide|nenn\w*|setz\w*|antworte|duz\w*|siez\w*|runde|lass")   # says how; “write”, “list” or “make” ask for something as well
_THEN = re.compile(r"^(?:always|never|immer|nie(?:mals)?|toujours|siempre|nunca|sempre|altijd|nooit)\s+(?:please\s+|bitte\s+)?(?:%s)(?![^\W_])|^(?:%s) (?:always|never|immer|nie(?:mals)?)(?![^\W_])" % (_HOW, _HOW))
_WE = re.compile(r"^(?:we (?:use|write|call|spell|say|put)|wir (?:nehmen|nutzen|verwenden|schreiben|nennen|setzen))(?![^\W_])")   # “no, in this project we use …”
_LATER = re.compile(r"^(?:from (?:now|here) on|in (?:the )?future(?! tense)|by default|as a rule|ab (?:jetzt|sofort|heute)|kunftig|in zukunft|desormais|a partir de ahora|de ahora en adelante|d'ora in poi|a partir de agora|every ?time|each time|whenever|jedes ?mal)(?![^\W_])|[^\W_](?:,? (?:from (?:now|here) on|in future|by default|as a rule|every ?time|each time|always|ab (?:jetzt|sofort)|kunftig|in zukunft|desormais|siempre|toujours|sempre))\W*$")
_HERE = re.compile(r"^(?:(?:in|for|with) (?:this|the|my) (?:\w+ )?(?:project|chat|conversation)|(?:in|fur) (?:diese[mrs]|das) (?:projekt|chat|unterhaltung)|dans ce projet|en este proyecto),? (?:please |bitte )?(?=\S)")   # “In this project, always …”: what follows is looked at by itself
_EVER = re.compile(r"^(?:always|never|immer|nie(?:mals)?|toujours|siempre|nunca|sempre)(?: [^\W_]+){2,8}\W*$")
_LIKE = re.compile(r"^i (?:(?:always|usually|generally|really) )?prefer |^i (?:always|usually|never) want |^ich (?:bevorzuge|will immer|mochte immer) |^je prefere |^prefiero |^preferisco ")
_NOTE = re.compile(r"^(?:remember|keep in mind|don'?t forget|make a note|note for (?:later|the future)|merk(?:e)? dir|vergiss nicht|retiens|recuerda|ricorda(?:ti)?)(?: (?:that|this|to|dass|que|che|:))?[:,]? (?=\S)")
_IT = re.compile(r"^(?:%s) (?:it|this|that|them|these|those|es|das|sie|ihn|diese\w*)(?![^\W_])" % _HOW)   # “make it shorter” is about what stands there
_WHAT = re.compile(r"^(?:what|who|why|when|where|which|how|is|are|was|were|does|did|can|could|would|should|will|was|wer|warum|wann|wo|welche\w*|wie|ist|sind|kann\w*)(?![^\W_])")
ABOUT = dict(   # of two about the same only the newer or narrower one counts. experience.py knows more of them
    currency=r"(?<![^\W_])(?:euros?|dollars?|pounds?|francs?|franken|yen|yuan|rupees?|kron\w+|zloty|usd|eur|gbp|chf|jpy)(?![^\W_])|[€$£¥]",
    place_of_date=r"(?<![^\W_])(?:date|datum)(?: \w+){0,3} (?:first|last|(?:at|in|to) the (?:front|start|beginning|end)|before|after|zuerst|zuletzt|vorne|voran|hinten|an den anfang|ans ende)(?![^\W_])|(?:start|begin|end)\w* with the date",
    form_of_date=r"(?<![^\W_])(?:yyyy|dd[./-]mm|mm[./-]dd|iso 8601|iso dates?)", english=r"(?<![^\W_])(?:british|american|australian|canadian) (?:english|spelling)")
ABOUT = {k: re.compile(v) for k, v in ABOUT.items()}
_FOR = r"(?<![^\W_])(?:in|for|to|of|on|my|our|your|all|every|under|below|when \w+ \w+|fur|bei|meine[nr]?|unsere[nr]?|jede[mnr]?|alle[nr]?)(?: [^\W_]+){0,2} (?:%s)(?![^\W_])"
KINDS = [(re.compile(_FOR % r), re.compile(w)) for r, w in (   # a correction about such a thing counts only where the task is about it: a small model put the end of a letter under every answer. What shows such a task is taken widely
    (r"letters?|e-?mails?|mails?|briefe?n?", r"letter|mail|message|note|write to|reply|respond|invit|thank|apolog|complain|cancel|card|brief|schreib|antwort|nachricht|einlad|kundig|bewerb|appl(?:y|ication)"),
    (r"file ?names?|names of (?:my |the )?files|dateinamen?", r"file|folder|name|call|save|scan|photo|picture|document|pdf|title|datei|nenn|heiss|speicher|ordner"),
    (r"code|scripts?|programs?|functions?", r"code|script|function|program|python|swift|java|html|css|sql|regex|app|bug|class|command|terminal|programm|funktion"),
    (r"summar(?:y|ies)|zusammenfassung(?:en)?", r"summar|sum up|short|recap|tl;?dr|main points|zusammenfass|kurz"))]


def fits(rule, text):
    """Whether a task is about the kind of thing that a rule names, if it names one of KINDS."""
    s, t = bare(rule), bare(text); return all(not r.search(s) or w.search(t) for r, w in KINDS)


def about(text):
    known = X.topic(text)[0]; s = bare(text); return known or next((k for k, r in ABOUT.items() if r.search(s)), '')


def wishes(text):
    """The sentences of a message that say how something is to be done: [dict(rule, sure, asked, no)]. sure: it says that it counts for later, or for a place. asked: “remember …”. no: it corrects what stood there.
    A text that was put in, a quotation, a question and a task are none. It rather finds too little."""
    text = X.seen(text)
    if len(text) > LONG or '```' in text: return []
    out, no, others = [], False, 0
    for part in text.split('\n'):
        if part.lstrip().startswith(('>', '|')): continue
        for s in re.split(r'(?<=[.!?…。！？])\s+', part.strip()):
            s = s.strip()
            if not s: continue
            said, rest = no, s; no = False
            while m := _CUE.match(b := bare(rest)):
                if m['no']: said = True
                left = b[m.end():]; n = len(re.findall(r'[^\W_]+', b[:m.end()])); rest = re.sub(r"^(?:\W*[^\W_]+){%d}\W*" % n, '', rest) if left else ''   # the same words, as they were written
                if not left: break
            if not rest: no = said; continue
            b = bare(rest)
            if b[-1:] in '?？' or _WHAT.match(b): others += 1; continue
            asked = _NOTE.match(b)
            if asked:
                n = len(re.findall(r'[^\W_]+', b[:asked.end()])); rest = re.sub(r"^(?:\W*[^\W_]+){%d}\W*" % n, '', rest); b = bare(rest)
            here = _HERE.match(b); b = b[here.end():] if here else b
            way, it = bool(_WAY.match(b)), bool(_IT.match(b)); how = way or bool(re.match(_HOW + r'(?![^\W_])', b)); there = bool(here or X._PROJECT.search(b) or X._CHAT.search(b) or X._WIDE.search(b)); once = bool(X.ONCE.search(b))
            sure = bool(asked or _THEN.match(b) or _LIKE.match(b) or _EVER.match(b) and about(rest) or _LATER.search(b) and re.search(r'(?<![^\W_])' + _HOW + r'(?![^\W_])', b) or there and (way or said and how or _WE.match(b) and (said or about(rest)))) and not X._THESE.search(b) and not (it and not asked)
            if once or not rest or not X.suggest(rest, 1) or len(rest) > 300: others += 1; continue
            if not sure and (it or X._THESE.search(b) or not how or not (said or way and about(rest))):
                others += 1
                if re.search(r':\s*\S', rest): return [dict(w, alone=False) for w in out][:4]   # “Translate: …”: what follows was put in
                continue
            out.append(dict(rule=rest[:1].upper() + rest[1:], sure=sure, asked=bool(asked), no=said))
        if part.rstrip().endswith(':') and len(part) < len(text) - 1: break   # what follows was put in
    return [dict(w, alone=not others) for w in out][:4]


def touches(text, rule):
    """Whether what is said for this time is about the same as a rule."""
    a, b = about(text), about(rule)
    return a == b if a and b else len({w for w in X.suggest(rule, 12) for z in X.suggest(text, 40) if X.same(w, z)}) >= 2


class Learn:
    """folder: of the memory; specialist.json stands beside it. host: what the app gives, each a function and called on the main thread, but for tell and keys:
    db() the database · remembers(room) the project of a chat, '' or None if it uses no notes · names() words of the person that never go out · stays(room) why a chat stays here, or '' ·
    doors(event, stop) the way to the web · helped(turn, on) the note on an answer, on=None only reads it · save(text) a file the person chooses ·
    away(room) whether another service or program answers there · services() the AI services that are connected already, as connected() gives them.
    main(f): runs f on the main thread for another one. later(f): runs f beside it, one after the other. tell(v): the page hears of it."""
    def __init__(self, folder, host, tell, main, clock=time.time, later=None, keys=lambda name: None, connected=None, seconds=None):
        self.folder, self.host, self.say, self.on_main, self.clock, self.keys, self.connected = pathlib.Path(folder), host, tell, main, clock, keys, connected
        self.mem, self.lock, self.offers, self.given, self.asked, self.picked, self.cards, self.left = X.Experience(folder, clock), threading.RLock(), {}, {}, set(), None, {}, {}; self.fresh = {}   # fresh: what was remembered since the start, which can be undone
        self.parts, self.jobs, self.later, self.seconds, self.looking, self.whole, self.made_whole, self.runs = None, None, later or self._later, seconds, threading.Lock(), None, None, {}
        on = self.mem.on; self.mem.on = lambda shelf: self.may('training') if shelf == 'learning' else on(shelf)   # one switch, kept in one place

    # ---- threads
    def _later(self, f):
        with self.lock:
            if not self.jobs: self.jobs = queue.SimpleQueue(); threading.Thread(target=self._work, daemon=True).start()
        self.jobs.put(f)

    def _work(self):
        while True: self._quiet(self.jobs.get())

    @staticmethod
    def _quiet(f):
        try: return f()
        except Refused: pass
        except Exception: traceback.print_exc()

    def _main(self, f): return f() if threading.current_thread() is threading.main_thread() else self.on_main(f)

    # ---- about a chat
    def _room(self, turn=None, room=None):
        """What is known about the chat of a message, or of a chat: with its name. None if it is gone."""
        db = self.host.db(); r = db.execute('select r.id,r.temp,r.trashed,r.project,r.local,r.title from rooms r' + (' join turns t on t.room=r.id where t.id=?' if room is None else ' where r.id=?'), (turn if room is None else room,)).fetchone()
        return r and dict(room=r[0], temp=bool(r[1]), trashed=bool(r[2]), project=r[3] or '', local=r[4] or '', title=r[5] or '')

    @staticmethod
    def _shut(r):
        """Why nothing of this chat is kept, or ''."""
        if not r: return 'That message is no longer there.'
        if r['trashed']: return 'This chat is in the Trash. Nothing of it is kept.'
        if r['temp']: return 'This is a temporary chat. Nothing of it is kept.'
        return 'This chat belongs to a legal case. Nothing of it is kept outside of it.' if X.legal(r) else ''

    # ---- before an answer
    def notes(self, notes, room, text='', slot=None, away=False, fresh=False):
        """The notes for a model, with the corrections that count here behind them. slot: the place of a message that is answered again. away: the text goes to another service or program: then nothing personal goes with it,
        and nothing that was said in a chat that stays on this computer. What the person says now for this time counts before what they said for good. fresh: it comes from the message box, where they may have pressed “Not this time”."""
        self.picked = None
        try:
            self.picked = got = self._pick(room, text, slot, away, fresh); return [*notes, *(SAID + h['rule'] for h in got['hits'])] if got else notes
        except Exception as e:
            if not isinstance(e, Refused): traceback.print_exc()
            return notes

    def _pick(self, room, text, slot, away, fresh):
        """Which corrections go with a message, and which stand back and why. None: this chat uses none."""
        project = self.host.remembers(room)
        if project is None: return None
        hits = self.mem.fit(text, places=dict(chat=str(room), project=project), turn='%d:%d' % (room, slot) if slot is not None else '', most=200, room=100000); once = X.ONCE.search(bare(text)); aside = []
        if once: aside = [dict(h, by='said') for h in hits if touches(text, h['rule'])]; hits = [h for h in hits if h['id'] not in {a['id'] for a in aside}]
        before = self.host.db().execute('select question from turns where room=? and active=1' + (' and slot<%d' % slot if slot is not None else '') + ' order by slot desc limit 1', (room,)).fetchone()   # “make it shorter” is about what was asked before
        hits = [h for h in hits if fits(h['rule'], text + '\n' + (before[0] if before else ''))]
        if away: hits = [h for h in hits if not h['personal'] and self._leaves(h['id'])]
        if fresh and (left := self.left.get(room)): aside += [dict(h, by='pressed') for h in hits if h['id'] in left]; hits = [h for h in hits if h['id'] not in left]
        if len(hits) > MOST or sum(len(h['rule']) for h in hits) > ROOM:   # the ones that share words with the message first, then the narrowest and newest
            there = X.words(text); near = sorted(range(len(hits)), key=lambda n: (-sum(X.hit(w, text, there) for w in X.suggest(hits[n]['rule'], 12)), n)); left, take = ROOM, []
            for n in near:
                if len(take) < MOST and len(hits[n]['rule']) <= left: take.append(n); left -= len(hits[n]['rule'])
            hits = [hits[n] for n in sorted(take)]
        return dict(hits=hits, aside=aside, room=room)

    def _leaves(self, i):
        """Whether a correction may go to another service: written in Preferences, or said in a chat that does not stay on this computer."""
        at = self.mem.get(i)['from']; r = self._room(at) if at else None; return not at or bool(r) and not r['local']

    def gave(self, turn):
        """These corrections really went with this message."""
        got, self.picked = self.picked, None; self.runs[turn] = dict(at=self.clock(), outside=[], sources=[])
        while len(self.runs) > OPEN: self.runs.pop(next(iter(self.runs)))
        if not got or not (got['hits'] or got['aside']): return
        self.given[turn] = got
        while len(self.given) > OPEN: self.given.pop(next(iter(self.given)))
        if pressed := [h['id'] for h in got['aside'] if h['by'] == 'pressed']:   # it holds for this message, also when that is answered again, and for no other
            self.left.pop(got['room'], None); at = '%d:%d' % tuple(self.host.db().execute('select room,slot from turns where id=?', (turn,)).fetchone()); self.later(lambda: [self.mem.override(i, at, own=True) for i in pressed])
        if got['hits']: self.later(lambda ids=[h['id'] for h in got['hits']]: self.mem.used(ids))

    # ---- after a message was stored
    def heard(self, turn, text, typed=True, edit=None, put=True):
        """A message of the person. typed: these are their own words, written or spoken, and said for the first time. put: something of it may have been put in from elsewhere, or nobody knows. edit: the message it takes the place of. Nothing is written on this thread, and nothing goes wrong here for the answer."""
        try: self.gave(turn)
        except Exception: traceback.print_exc()
        if typed: self.hear(turn, text, edit, put)

    def hear(self, turn, text, edit=None, put=True):
        """The words of the person in this message, or to the task that began with it: written or spoken, the same rules. Only what they said themselves is ever given to it. What a page, a file, a window or a model says is not.
        Only a message of one line that says nothing but the wish, and into which nothing was put, is kept without a question."""
        try:
            if not (found := wishes(text)): return
            r = self._room(turn)
            if self._shut(r): return
            before = bool(self.host.db().execute('select 1 from turns where room=? and id<? and response is not null', (r['room'], turn)).fetchone())
            own = put is False and '\n' not in text.strip() and all(w['alone'] for w in found); self.later(lambda: self._heard(turn, r, found, edit, before, own))
        except Exception: traceback.print_exc()

    def _heard(self, turn, r, found, edit, before, own=False):
        if not self.mem.on('corrections'): return
        old = [x for x in self.mem.view('corrections') if edit and x['from'] == edit]; own = own and bool(old or not edit)   # what an earlier message was made of is not known any more, unless a wish of it was kept
        old = old[0]['id'] if len(old) == 1 and len(found) == 1 and bare(old[0]['rule']) != bare(found[0]['rule']) else None
        for w in found:
            v = self.mem.lasting(w['rule'], r['project'], str(turn))
            if w['sure'] and v['last'] == 'once' and w['asked']: v['last'] = 'unsure'
            if w['sure'] and v['last'] == 'unsure' and w['asked'] and not X.ONCE.search(bare(w['rule'])): v.update(last='lasting', scope='project' if r['project'] else 'person')   # “remember” says it
            if w['sure'] and v['last'] == 'lasting' and own: self._keep(turn, r, w['rule'], v['scope'], old)
            elif w['sure'] and v['last'] == 'lasting': self._offer(turn, r, w['rule'])
            elif v['last'] == 'unsure' and (w['sure'] or before and (w['no'] or w['alone'])): self._offer(turn, r, w['rule'])

    def moved(self, old, new):
        """A task has begun, and its message took the place of the one that asked for it."""
        def go():
            self._quiet(lambda: self.mem.moved(old, new, own=True))
            for o in [o for o in self.offers.values() if o['turn'] == old]: self.tell(gone=o['id']); o['turn'] = new; self.tell(offer=dict(o))
        self.later(go)

    def _place(self, r, scope): return dict(chat=str(r['room']), project=r['project']).get(scope, '')

    def _keep(self, turn, r, rule, scope, replaces=None, quiet=False):
        had = {x['id']: x for x in self.mem.view('corrections')}
        try: got = self.mem.correct(rule, scope, self._place(r, scope), about=about(rule), turn=turn, room=dict(r, there=True), own=True, replaces=replaces)
        except Refused as e:
            if not quiet: self.tell(said='This was not remembered. ' + str(e))
            raise
        c = got['record']; again = had.get(c['id'])
        if self._shut(self._main(lambda: self._room(turn))):   # deleted while it was written
            if not again: self.mem.forget(c['id'], own=True)
            return None
        over = [x['rule'] for x in got['conflicts'] if x['counts'] == 'this one']; under = [x for x in got['conflicts'] if x['counts'] != 'this one']
        says = '%s %s: “%s”' % ('Remembered' if not again else 'This was remembered already' if again['on'] else 'Remembered again', self._where(c), c['rule']) + (' It counts before “%s”.' % over[0] if over else '') + (' For %s, “%s” still counts.' % (X.WHERE[under[0]['scope']], under[0]['rule']) if under else '')
        if not again or not again['on']: self.fresh[c['id']] = turn
        while len(self.fresh) > OPEN: self.fresh.pop(next(iter(self.fresh)))
        if not quiet: self.tell(kept=dict(id=c['id'], turn=turn, room=r['room'], text=c['rule'], scope=c['scope'], project=r['project'] or None, undo=not again or not again['on'], again=bool(again), says=says))
        return c

    @staticmethod
    def _where(c): return dict(person='for all chats', chat='for this chat', task='for this task').get(c['scope']) or 'for the project “%s”' % c['place']

    def _offer(self, turn, r, rule):
        key = X.digest([r['room'], bare(rule)])
        with self.lock:
            if key in self.asked: return
            self.asked.add(key); o = dict(id='O-' + secrets.token_hex(6), turn=turn, room=r['room'], text=rule, project=r['project'] or None); self.offers[o['id']] = o
            while len(self.offers) > OPEN: self.offers.pop(next(iter(self.offers)))
        try: self.mem._correction(rule, 'chat', str(r['room']))   # nobody is asked about what would be refused
        except Refused: self.offers.pop(o['id'], None); return
        self.tell(offer=dict(o))

    def tell(self, **v): self.say(v)

    # ---- when something is deleted. At once and on the spot: these files are gone from the disk when the chat is
    def _drop(self, **where):
        try: return self.mem.forget_where(own=True, **where)
        except Refused as e: self.tell(said='What was remembered from there is not removed yet. ' + str(e))

    def lost(self, turns):
        """Messages were deleted."""
        turns = set(turns)
        if not turns: return
        self._drop(turns=turns)
        for i in [i for i, o in self.offers.items() if o['turn'] in turns]: self.offers.pop(i, None); self.tell(gone=i)
        for t in turns: self.given.pop(t, None); self.runs.pop(t, None)
        self._empty(turns)

    def _empty(self, turns=None):
        """The questions that wait, of these messages or all, and every set-aside copy of the file they stand in. Whether that worked; if not, the person is told, and the next start does it."""
        if not self._outside(False) and not any(self.folder.parent.glob('specialist.json.damaged-*')): return True
        try: self.book.forget(turns); return True
        except OSError as e: self.tell(said=str(e)); return False

    def begin(self):
        """Once, at the start of the app: what was to be forgotten or taken back when it ended is brought to its end. On the main thread; the files are read beside it."""
        there = {i for i, in self.host.db().execute('select id from turns')}

        def go():
            if self.mem.finished in ('all', 'questions') and self._empty(): self.mem.done()   # until then the note about it stays
            lost = {r['from'] for n in ('corrections', 'procedures', 'knowledge', 'records', 'examples') for r in self._rows(n) if type(r.get('from')) is int} - there
            if lost: self._drop(turns=lost)
            if self._outside(False) and (old := {t for q in self.book.v['pending'] if (t := self._turn(q['origin'])) is not None} - there): self._empty(old)
            self._settle()
        self.later(go)

    def _settle(self):
        """While training is off no example is approved and no snapshot can be used, whatever happened when it was switched off."""
        if not self.may('training') and (any(r['state'] == 'approved' for r in self._rows('examples')) or any(s['state'] == 'frozen' for s in self._rows('snapshots'))): self.mem.switch('learning', False, own=True)

    def gone(self, rooms, only=False):
        """Chats were deleted for good. only: these are the ones that are left, at the start of the app."""
        if only: self.begin()
        rooms = {str(r) for r in rooms}
        if only: rooms = {x[k] for n in ('corrections', 'procedures', 'knowledge') for x, k in ((r, 'place') for r in self._rows(n)) if x['scope'] == 'chat'} - rooms
        for r in rooms: self._drop(places=dict(chat=r))

    def _rows(self, n):
        try: return self.mem.view(n)
        except Refused: return []

    def clear(self):
        """Everything that is remembered goes, with the questions that wait and every set-aside copy. The switches stay as they are."""
        for c in list(self.cards.values()): c['done'].set()   # a question that is being asked holds words of a chat: nothing is sent
        well = self._empty()
        try: got = self.mem.forget_all(own=True)
        except Refused as e: self.tell(said=str(e)); return None
        finally: self.offers.clear(); self.given.clear(); self.runs.clear(); self.left.clear(); self.asked.clear(); self.fresh.clear(); self.picked = None
        if not well: self.mem.begin('questions'); return None   # tried again now and then, and at the next start
        if got['versions']: self.tell(said=got['say'])   # what an engine learned from it stays in that engine
        return got['say']

    # ---- help from outside. It is loaded when it is first needed, and not at all while nobody has used it
    def _outside(self, make=True):
        with self.lock:
            if not self.parts and (make or (self.folder.parent / 'specialist.json').exists()):
                S = types.SimpleNamespace(**runpy.run_path(str(HERE / 'specialist.py'))); book = S.Book(self.folder.parent, self.clock); names = lambda: self._main(self.host.names); opened = threading.local(); me = self

                def doors(event, stop):
                    got = self.host.doors(event, stop); opened.now = [*getattr(opened, 'now', []), got[1]] if got else getattr(opened, 'now', []); return got

                class Look(S.Research):
                    def look(self, *a, **k):
                        was, opened.now = getattr(opened, 'now', []), []
                        try: return super().look(*a, **k)
                        finally:
                            for w in opened.now:
                                with contextlib.suppress(Exception): getattr(w, 'close', lambda: None)()
                            opened.now = was

                    def research(self, event, question, stop=None):
                        """For the engine. Nobody wrote these words, so the person sees them, and who gets them, before they go out. What waited had this yes when it was put there."""
                        mine, took = copy.copy(self), [0]

                        def seen(e, s):
                            if why := me._stays((e or {}).get('origin')): raise S.Refused('permission', 'Nothing was looked up. ' + why)
                            if d := self.doors(e, s):
                                q, to = S.public(question, self.names), getattr(d[1], 'card', None) or []; look = S._of('redact.py')['doubts'](q); began = self.clock()
                                card = dict(id='W-' + secrets.token_hex(6), mark=X.digest([q, [w['host'] for w in to]]), what='web', provider=', '.join(w['name'] for w in to) or 'The web search of DENBOX', model=None, host=', '.join(w['host'] for w in to if w['host']) or 'The web', told=' '.join(w['told'] for w in to if w['told']) or None,
                                            purpose='To look up what the engine does not know.', cost='It may cost money.' if any(w['paid'] for w in to) else 'Nothing', text=q, until=began + S.CARD,
                                            left=['Pages that are found this way are opened then. Each sees your internet address.', *(['DENBOX cannot tell whether this is private: %s. Look closely.' % ', '.join(look)] if look else [])])
                                yes = me.ask(card, e, s, 'research'); took[0] += self.clock() - began
                                if yes != card['mark']: raise S.Refused('permission', 'Nothing was looked up. You did not say yes to it.')
                            return d
                        mine.doors = seen; r = super(Look, mine).research(event, question, stop); r['waited'] = round(r['waited'] + took[0], 3); return r

                class Ask(S.Specialist):
                    def send(self, i, *a, **k):
                        c = self.cards.get(i)
                        try: return super().send(i, *a, **k)
                        except S.Refused: c = None; raise   # nothing went out
                        finally: c and me._went(c['origin'], c['card'])
                book.hooks.append(self._turned)
                self.parts = types.SimpleNamespace(S=S, book=book, specialist=Ask(book, self.keys, names, self._stays, self.ask, **(dict(seconds=self.seconds) if self.seconds else {})), research=Look(book, doors, names, self._wanted, **(dict(connected=self.connected) if self.connected else {})))
            return self.parts

    book = property(lambda s: s._outside().book)
    specialist = property(lambda s: s._outside().specialist)
    research = property(lambda s: s._outside().research)

    def may(self, name):
        """Whether one of the three switches is on. The file is not even read while nobody has used it."""
        return bool(self._outside(False)) and self.book.may(name)

    def _turned(self, name, on):
        """A switch is being turned, by the person or by the part itself. Training takes every approval back: when it goes off, and once more before it goes on, in case that did not work. The page reads anew."""
        try:
            if name == 'training': self.mem.switch('learning', on, own=True)
        finally: self.tell(changed=True)

    def _went(self, origin, card):
        """A text went out for this answer, or may have. Without the text."""
        if r := self.runs.get(self._turn(origin)): r['outside'].append(dict(provider=card['provider'], purpose=card['purpose'], at=self.clock(), cost=card['cost'], chars=len(card['text'])))

    @staticmethod
    def _turn(origin): m = re.fullmatch(r'turn:(\d{1,18})', str(origin)); return int(m[1]) if m else None

    def _stays(self, origin):
        """Why nothing from there goes to an AI service, or ''."""
        turn = self._turn(origin)
        def look():
            r = self._room(turn) if turn is not None else None
            return self._shut(r) or self.host.stays(r['room'])
        return self._main(look)

    def _wanted(self, origin, revision): return not self._main(lambda: self._shut(self._room(self._turn(origin) or 0)))

    def ask(self, card, event, stop, name='outside'):
        """The card of one request on the page, or of one question to the web, until the person has answered. Gives the mark of what they said yes to, or None."""
        done = threading.Event(); shown = dict(id=card['id'], mark=card['mark'], what=card.get('what', 'ai'), provider=card['provider'], model=card['model'], place=card['host'], told=card['told'], purpose=card['purpose'], cost=card['cost'], parts=[dict(title='What is sent, word for word', text=card['text'])], left=card['left'])
        self.cards[card['id']] = c = dict(shown=shown, done=done, yes=None); self.tell(outside=shown)
        try:
            while not done.wait(.1):
                if stop and stop.is_set() or self.clock() > card['until'] or not self.book.may(name): break
            return c['yes']
        finally: self.cards.pop(card['id'], None); self.tell(gone=card['id'])

    # ---- the engine itself asks for help: broker.py calls these through the host. Nothing of its own words, of the person or of a page is in the question (broker.question), and what comes back does nothing
    @staticmethod
    def _of(event):
        """The event by the message it belongs to. One that belongs to none has no chat whose rules could be looked at, so nothing goes out for it."""
        t = event.get('turn'); return dict(event, origin='turn:%d' % t) if type(t) is int else None

    def asks(self, event):
        """Whether the engine may put a question to the AI service now: its own switch, the rules of the chat, the connection and the service. The yes to the words comes on top."""
        try: e = self._of(event); return bool(e) and self.may('outside') and not self._stays(e['origin']) and self.specialist.consults(e)
        except Exception: return False

    def looks(self, event):
        """The same for a question to the web."""
        try: e = self._of(event); return bool(e) and self.may('research') and not self._stays(e['origin']) and self.research.researches(e)
        except Exception: return False

    def advise(self, event, draft, stop=None):
        """One question of the engine to the AI service: the card, the yes, the answer. Of the answer nothing goes on but which of the choices it names, in the words that DENBOX gave them. The engine then decides by itself, and what it
        decides goes through its numbers, its permission and its proof like everything else."""
        if not self.asks(event): return dict(state='refused', why='permission', says='No service outside may be asked.', quoted=[], waited=0)
        got = self.specialist.consult(self._of(event), draft, stop, check=chosen(draft))
        if got['state'] == 'seen': return dict(got, quoted=[{'from': got['quoted'][0]['from'], 'text': 'It would choose this: %s.' % got['proposal']['decision']}])
        if got['why'] != 'permission': self.tell(said=got['says'])   # they said yes to it, so they hear what became of it
        return dict(got, quoted=[], **(dict(state='failed', why='network') if got['state'] == 'unknown' else {}))   # only whether the question arrived is not known. Nothing was done here, so nothing here is open

    def look_up(self, event, question, stop=None):
        if not self.looks(event): return dict(state='refused', why='permission', says='Nothing may be looked up for this.', quoted=[], waited=0)
        return self.research.research(self._of(event), question, stop)

    def tick(self):
        """Now and then: what could not be written is written. When questions wait and there is a connection again, they are looked up, each once."""
        if self.parts and self.book.unsaved: self.later(self.book.retry)
        if self.may('training'): self._names()
        if not self._outside(False) or self.looking.locked() or not self.book.may('research') or not any(q['state'] == 'waiting' for q in self.research.waiting()): return
        threading.Thread(target=self.resume, daemon=True).start()

    def resume(self):
        if not self.looking.acquire(blocking=False): return []
        try:
            waited = {q['id']: q for q in self.research.waiting()}; out = self.research.resume()
            for r in out:
                q = waited.get(r['id'], {}).get('question', '')
                if r['found']:
                    at = self._main(lambda: self._room(self._turn(r['origin']) or 0))
                    run = self.runs.get(self._turn(r['origin']))
                    for k in self.research.records(r['found']) if at else ():
                        if run: run['sources'].append(dict(name=k['source'], place=None, at=k['fetched']))
                        with contextlib.suppress(Refused): self.mem.know(**k, scope='project' if at['project'] else 'person', place=at['project'], turn=self._turn(r['origin']), room=dict(at, there=True))
                self.tell(said='“%s”: %s' % (q, r['says']))
            if out: self.tell(changed=True)
            return out
        finally: self.looking.release()

    # ---- the switches, and the training
    def switches(self):
        return [dict(id=k, name=v, on=self.may(k)) for k, v in SWITCHES.items()]

    def switch(self, name, on):
        if name not in SWITCHES: raise Refused('There is no such switch.')
        if on and self.may(name): return self.switches()
        if on or self._outside(False):
            try: self.book.permit(name, on)
            except OSError: raise Refused('That could not be written down, so it is still switched off. Is the disk full?')
            except Refused as e:
                if on: raise
                self.tell(said='It is switched off. ' + str(e))
            if name == 'training' and on: self._names()
        if self.trouble(): self.tell(said=self.trouble())
        return self.switches()

    def _names(self):
        """The words of this person that no example may hold. Read on the main thread, before somebody waits for them."""
        self.mem.rules.names = list(self._main(self.host.names))

    def trouble(self):
        """What the person has to know about these files, or ''."""
        return ' '.join(dict.fromkeys(t for t in ((self.book.told, self.book.unsaved) if self.parts else ()) if t))

    def holds(self, i, mark):
        """Whether a training with this snapshot may begin, go on, or be used: asked before the start, at each saved point and before a version is used. The switch is on, and nothing in it withdrawn or changed."""
        try: return self.may('training') and self.mem.holds(i, mark)
        except Exception: return False

    # ---- what the page asks: the names and forms of enginepage.py
    def open(self): return dict(offers=[dict(o) for o in self.offers.values()], outside=next((c['shown'] for c in list(self.cards.values())), None))

    def shelves(self):
        """What this file knows of the page's view. A shelf that cannot be read is None."""
        def rows(n, f, keep=lambda r: True):
            try: return [f(r) for r in reversed(self.mem.view(n)) if keep(r)]
            except Refused: return None
        def memory(r):
            c = self.mem.card(r['id']); w = r['when']; title = self._main(lambda: self._room(room=int(r['place']))) if r['scope'] == 'chat' and r['place'].isdigit() else None
            return dict(id=r['id'], scope=r['scope'], where=title['title'] if title else r['place'] or None if r['scope'] != 'chat' else None, text=r['rule'], when=', '.join(w['words']) or None, source=c['source'], why=c['believed'], at=r['at'], on=r['on'], used=r['used'], edit=True)
        until = self.clock()
        return dict(allowed={k: self.may(k) for k in SWITCHES}, service=self._service(), trouble=self.trouble() or None, waiting=self.waits(), memory=rows('corrections', memory),
            procedures=rows('procedures', lambda r: dict(id=r['id'], name=r['title'], when=r['kind'], state={'in use': 'used'}.get(r['state'], r['state']), tried=len(r['runs']), worked=sum(x['ok'] for x in r['runs']), version=r['versions']['app'], on=r['on'])),
            knowledge=rows('knowledge', lambda r: dict(id=r['id'], claim=r['claim'], source=r['source'], fetched=r['fetched'], until=r['good_until'], old=not r['fetched'] - 300 <= until < r['good_until'])),
            examples=rows('examples', lambda r: dict(id=r['id'], title=str(r['request'].get('goal') or 'A situation')[:80], source={'made': 'Made up for practice'}.get(r['source']['kind'], 'From the work of the engine'), at=r['at']), lambda r: r['state'] == 'review'))

    def _service(self):
        """The AI service that was chosen for the engine, and what is missing before it could be asked: said from what is written down here, without asking the service."""
        s = self._outside(False) and self.specialist.service(); out = dict(name='', model=None, told=None, missing='No AI service is chosen for the engine, so none can be asked.', free=not self.parts or self.book.v['free_only'])
        if not s: return out
        out.update(name=dict(huggingface='Hugging Face', ollama='Ollama', lmstudio='LM Studio').get(s['kind']) or s['address'].split('://')[-1], model=s['model'] + (' at ' + s['company'] if s['company'] else ''))
        try: r = self.specialist._route(); out.update(name=r['name'], told=r['told']); self.specialist._key(r); out['missing'] = ''
        except ValueError as e: out['missing'] = str(e).removeprefix(self.parts.S.NOT)
        return out

    def services(self):
        """The services to choose from: only those that the person has connected already."""
        return dict(rows=self._main(self.host.services))

    def service(self, kind, model=None, company=None):
        """The choice of the person, or 'none'. It allows nothing: every question is still shown with its exact words and its destination, and asks."""
        try:
            if kind != 'none':
                if kind not in {s['kind'] for s in self.services()['rows']}: raise Refused('DENBOX AI is not connected to it. Connect it first in Preferences, Model.')
                self.specialist.setup(kind, model or '', company=company or '')
            elif self._outside(False):
                with self.book.change() as v: v['service'] = None
                self.specialist.revoke()
        except OSError: raise Refused('That could not be written down, so nothing has changed. Is the disk full?')
        return self.view()

    def free(self, on):
        """Whether only a service is asked that costs nothing. On from the beginning."""
        try: self.book.free_only(on)
        except OSError: raise Refused('That could not be written down, so nothing has changed. Is the disk full?')
        return self.view()

    def view(self): return self.whole() if self.whole else self.shelves()

    def allow(self, what, on): self.switch(what, on); return self.view()

    def _is(self, id, kind, states=None):
        """The page can do to a thing only what its controls show there: the number has to be of this shelf, and the thing in a state in which the control is there."""
        r = self.mem.get(id) if str(id)[:2] == kind + '-' else None
        if not r or states and r['state'] not in states: raise Refused('That was not understood, so nothing was done.' if not r else 'That cannot be done with it any more. Look at the list again.')
        return r

    def memory(self, id, do):
        self._is(id, 'C'); self.mem.forget(id, own=True) if do == 'forget' else self.mem.change(id, own=True, on=do == 'on'); return self.view()

    def memorytext(self, id, text): self._is(id, 'C'); self.mem.change(id, own=True, rule=text, about=about(text)); return self.view()

    def procedure(self, id, do):
        r = self._is(id, 'P', None if do == 'forget' else ('candidate', 'proven', 'in use'))
        if do == 'forget': self.mem.forget(id, own=True)
        elif do == 'on' and r['state'] == 'proven': self.mem.use(id, own=True)
        else: self.mem.change(id, own=True, on=do == 'on')
        return self.view()

    def knowledge(self, id, do='forget'): self._is(id, 'K'); self.mem.forget(id, own=True); return self.view()

    def export(self): return dict(saved=bool(self._main(lambda: self.host.save(self.mem.export()))))

    def example(self, id):
        r = self._is(id, 'X', ('review',)); nice = lambda v: json.dumps(v, ensure_ascii=False, indent=1); look = self.mem.rules.part('dataset.py')['REDACT']['doubts'](X.compact([r['request'], r['decision']]).replace('"', ' " '))
        return dict(id=id, mark=X.digest([r['request'], r['decision']]), title=str(r['request'].get('goal') or 'A situation')[:80], parts=[dict(title='The situation', text=nice(r['request'])), dict(title='What was right', text=nice(r['decision'])), dict(title='How it is known', text=r['verified']['what']), *([dict(title='Look at this closely: DENBOX cannot tell whether it is private', text=', '.join(look))] if look else [])])

    def examplesay(self, id, mark, ok):
        if self.example(id)['mark'] != mark: raise Refused('This example has changed since you read it. Read it again first.')
        self.mem.approve(id, own=True) if ok else self.mem.reject(id, own=True); return self.view()

    def keep(self, id, where):
        """The answer to a question that was asked under a message. where: 'here', 'project', 'always' or 'no'."""
        o = self.offers.get(id)
        if not o: raise Refused('This question is no longer open.')
        if where == 'no': self.offers.pop(id, None); return dict(said='Not kept.')
        r = self._main(lambda: self._room(o['turn'])); why = self._shut(r)
        if why: self.offers.pop(id, None); raise Refused(why)
        c = self._keep(o['turn'], r, o['text'], dict(here='chat', project='project', always='person')[where], quiet=True)
        if not c: raise Refused('That message is no longer there.')
        self.offers.pop(id, None); return dict(said='Remembered %s.' % self._where(c))

    def made(self, turn, room):
        """What this file knows about how an answer was made. "This helped", "Remember" and "Train on this" are three things."""
        self._here(turn, room); mine = lambda n: [r for r in self._rows(n) if r['from'] == turn]; run, g = self.runs.get(turn), self.given.get(turn) or dict(hits=[], aside=[])
        did = [dict(text='Gave your correction along: “%s”' % h['rule'], by='code', state='done', at=run['at']) for h in g['hits']] + [dict(text='Left your correction out for this one, because you %s: “%s”' % (dict(said='said something else', pressed='pressed “Not this time”')[h['by']], h['rule']), by='code', state='done', at=run['at']) for h in g['aside']] if run else None
        return dict(did=did, sources=list(run['sources']) if run else None, outside=list(run['outside']) if run else None, helped=bool(self._main(lambda: self.host.helped(turn, None))), remember=bool(mine('corrections')), train=bool(mine('examples')) if mine('records') else None)

    def _here(self, turn, room):
        r = self._main(lambda: self._room(turn))
        if not r or r['room'] != room: raise Refused('That message is no longer there.')
        return r

    def mark(self, turn, room, what, on):
        r = self._here(turn, room)
        if what == 'helped': self._main(lambda: self.host.helped(turn, on))   # a note, and nothing else
        elif not on: self._drop(turns={turn}) if what == 'remember' else [self.mem.reject(x['id'], own=True) for x in self._rows('examples') if x['from'] == turn]
        elif self._shut(r): raise Refused(self._shut(r))
        elif what == 'remember':
            q = self._main(lambda: self.host.db().execute('select question from turns where id=?', (turn,)).fetchone()[0]); found = wishes(q)
            if not found: raise Refused('There is no wish in this message that could be remembered. Write it in one sentence, for example: Always put the date first in file names.')
            alone = '\n' not in q.strip() and all(w['alone'] for w in found)
            for w in found:   # with other words around it the person sees first what would be kept
                if alone: self._keep(turn, r, w['rule'], 'project' if r['project'] else 'person', quiet=True)
                else: self.asked.discard(X.digest([r['room'], bare(w['rule'])])); self._offer(turn, r, w['rule'])
        else:
            have = [x for x in self._rows('records') if x['from'] == turn]
            if not have: raise Refused('The DENBOX engine kept nothing of this answer, so there is no example in it.' + ('' if self.may('training') else ' Learning from examples is switched off.'))
            for x in have: self.mem.nominate(x['id'], 'You put it forward yourself.', own=True)
        return self.made_whole(turn, room) if self.made_whole else self.made(turn, room)

    def outside(self, id, mark, ok):
        c = self.cards.get(id)
        if not c: raise Refused('This question is no longer open.')
        if ok and mark != c['shown']['mark']: c['done'].set(); raise Refused('Nothing was sent: what would be sent is not what you were shown.')
        c['yes'] = mark if ok else None; c['done'].set(); return dict(said='Being asked now.' if ok else 'Nothing is sent.')

    # ---- what the page asks beyond that
    def undo(self, id):
        """Right after "Remembered": as if it had not been said."""
        if id not in self.fresh: raise Refused('This cannot be undone here any more. It stands in Preferences, DENBOX engine.')
        self.mem.forget(id, own=True); self.fresh.pop(id, None); return dict(said='Not remembered.')

    def widen(self, id):
        """It counts in every chat, not only in the project."""
        return dict(said='Remembered %s.' % self._where(self.mem.change(id, own=True, scope='person', place='')))

    def once(self, id, turn):
        """Not this time: it does not count for this message, also when that is answered again, and counts again for the next one."""
        row = self._main(lambda: self.host.db().execute('select room,slot from turns where id=?', (turn,)).fetchone())
        if not row: raise Refused('That message is no longer there.')
        r = self.mem.override(id, '%d:%d' % tuple(row), own=True); return dict(said='It does not count for this message. Ask again to have it answered without it.', doubt=r['doubt'])

    def along(self, room, text):
        """Which corrections would go with the message that is being written, before it is sent: on=False is one that the person leaves out this time."""
        try: got = self._pick(room, text, None, self.host.away(room), True)
        except Refused: got = None
        if not got: return dict(rows=[])
        out = [h for h in got['aside'] if h['by'] == 'pressed']
        if room in self.left: self.left[room] = {h['id'] for h in out}   # another message by now: what does not fit it is forgotten
        return dict(rows=[dict(id=h['id'], text=h['rule'], on=on) for hs, on in ((got['hits'], True), (out, False)) for h in hs])

    def leave(self, id, room, out):
        """“Not this time”, pressed before the message is sent. It counts for the next message of this chat and is then over."""
        self._is(id, 'C'); have = self.left.setdefault(room, set()); have.add(id) if out else have.discard(id)
        while len(self.left) > OPEN: self.left.pop(next(iter(self.left)))
        return dict(said='Left out for this message.' if out else 'It goes along again.')

    def why(self, turn):
        """Which corrections went with an answer, why, and which stood back. Known while the app runs."""
        g = self.given.get(turn) or dict(hits=[], aside=[])
        return dict(used=[{k: h[k] for k in ('id', 'rule', 'scope', 'why', 'over')} for h in g['hits']], aside=[dict(id=h['id'], rule=h['rule'], why=dict(said='You said something else for this time.', pressed='You pressed “Not this time”.')[h['by']]) for h in g['aside']])

    def wait(self, question, turn):
        """The person says yes to this question being looked up when there is a connection again."""
        why = self._shut(self._main(lambda: self._room(turn)))
        if why: raise Refused(why)
        self.research.later(question, approved=True, origin='turn:%d' % turn); return self.waiting()

    def waits(self): return [{k: q[k] for k in ('id', 'question', 'at', 'until', 'state')} for q in self.research.waiting()] if self._outside(False) else []
    def waiting(self): return dict(waiting=self.waits())

    def withdraw(self, id):
        if self._outside(False): self.research.drop(id)
        return self.waiting()

    OPS = dict(undo=dict(id=str))   # the one thing the page sends by the action `learn`. Everything else goes through enginepage.py

    def do(self, x):
        """One message of the page: dict(op, args). Everything in it is looked at first. The text of an error is for the person."""
        op, args = x.get('op'), x.get('args'); args = {} if args is None else args; form = self.OPS.get(op) if type(op) is str else None
        if form is None or type(args) is not dict or set(args) != set(form) or not all(args[k] in t if isinstance(t, tuple) else type(args[k]) is t for k, t in form.items()) or any(type(v) is str and len(v) > 2000 or type(v) is int and not 0 <= v < 2 ** 53 for v in args.values()): raise Refused('That was not understood, so nothing was done.')
        try: return getattr(self, op)(**args)
        except Refused: raise
        except ValueError as e:
            if type(e).__name__ == 'Refused': raise Refused(str(e))   # the same word of specialist.py
            raise

    def page(self, engine, problem=None):
        """Puts these functions on what enginepage.do() asks. engine.parts = dict(view=[…], made=[…]) takes the functions of the other parts, before or after this: view() gives the fields it knows (engine, rules, lately,
        workflows, versions), made(turn, room) its lists, None for what it does not know. problem: the error whose text the page shows."""
        def told(f):
            def go(**a):
                try: return f(**a)
                except ValueError as e: raise (problem or Refused)(str(e)) if type(e).__name__ == 'Refused' else e
            return go
        engine.parts = getattr(engine, 'parts', None) or dict(view=[], made=[]); blank = dict(engine=dict(dict.fromkeys(('why', 'model', 'bytes', 'memory', 'context', 'deep', 'revision')), state='unknown'), rules=None, lately=None, workflows=None, versions=None)
        self.whole = lambda: {**blank, **{k: v for f in engine.parts['view'] for k, v in f().items() if k in blank}, **self.shelves()}

        def laid(turn, room):   # one list from all parts. An empty one only if none of them says “not known”
            mine = self.made(turn, room); all_ = [mine, *(f(turn, room) for f in engine.parts['made'])]
            for k in ('did', 'sources', 'outside', 'uncertain'): rows = [p[k] for p in all_ if k in p]; mine[k] = [x for r in rows for x in r or ()] or (None if None in rows or not rows else [])
            return mine
        self.made_whole = laid
        engine.view, engine.made = told(lambda: self.whole()), told(lambda turn, room: self.made_whole(turn, room))
        engine.withdraw = told(lambda id: (self.withdraw(id), self.view())[1])
        for n in ('open', 'allow', 'services', 'service', 'free', 'along', 'leave', 'memory', 'memorytext', 'export', 'procedure', 'knowledge', 'example', 'examplesay', 'keep', 'mark', 'outside'): setattr(engine, n, told(getattr(self, n)))


def chosen(draft):
    """The check of an answer to a question of the engine: check(text) → the one choice that it names first, as the question had it. Whatever else it says is left behind. No choice, or an answer that only names what was not asked: refused."""
    flat = lambda t: ' %s ' % ' '.join(re.findall(r'[^\W_]+', bare(t))); choices = [c for f in draft.get('facts') or () if f.get('what') in ('Choices', 'More choices') for c in str(f['value']).split('; ')]

    def check(text):
        said = flat(text); at = sorted((said.index(flat(c)), -len(c), c) for c in choices if flat(c) in said)
        if not at: raise ValueError('It names none of the choices.')
        return at[0][2]
    return check


def names(db, more=()):
    """Words of this person that never stand in a question for the web or for a service: names of projects, assistants, files and of chats they named themselves. A chat that has its name from its first message is not one of them."""
    out = [*more, *(r[0] for r in db.execute("select distinct project from rooms where project<>''")), *(r[0] for r in db.execute('select name from assistants'))]
    for title, first in db.execute('select r.title,(select question from turns where room=r.id order by slot,id limit 1) from rooms r where r.temp=0'):
        t = bare(title or '').rstrip(' .…'); known = t in ('', 'new chat', 'temporary chat') or bare(first or '').startswith(t)
        if not known: out.append(title)
    for a, in db.execute("select attached from turns where coalesce(attached,'') not in ('','[]')"):
        with contextlib.suppress(ValueError, TypeError, AttributeError): out += [pathlib.PurePath(f['name']).stem for f in json.loads(a) if isinstance(f, dict) and isinstance(f.get('name'), str)]
    return [n.removeprefix('Case: ') for n in dict.fromkeys(out) if isinstance(n, str) and n.strip()]


def connected(servers, token, used=()):
    """The AI services this person has connected already, for the engine to choose from: [dict(kind, name, place, here, models)]. servers: what servers.py has. token: whether the one of the cloud models is kept.
    used: the models that are chosen in the app, so that they need not be looked for. No key is in it, and nothing is asked to find out."""
    mine = lambda k: [dict(model=m, company=c or None) for m, _, c in dict.fromkeys(str(e['model']).partition(':') if k == 'cloud' else (str(e['model']), '', '') for e in used if e and e.get('runtime') == k and e.get('model'))]
    out = [dict(kind=k, name=s['name'], place=c['address'].split('://')[-1], here=s['local'], models=mine(k)) for k, c in servers['connections']().items() for s in [servers['state'](k)]]
    return out + ([dict(kind='huggingface', name='Hugging Face', place='router.huggingface.co', here=False, models=[m for m in mine('cloud') if m['company']])] if token else [])


def door(gate, pages, web, window, browse, barred, robots, stop):
    """The way to the web for a question nobody sits beside: public search and pages, by the rules of gate.py. What would need a question to the person there is not done."""
    leave = gate['Leave'](gate['Gate'](stop), lambda **shown: (False, False, ''), ''); leave.covered = frozenset(('search', 'read'))
    return leave, pages['Pages'](web, window, browse, stop, rules=lambda a: not barred(a) and robots.may(a))
