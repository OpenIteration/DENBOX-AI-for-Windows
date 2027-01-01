"""The tools of the engine that belongs to DENBOX (brain.py, docs/ENGINE.md): what it may look at and what it may ask for, as a closed list. The engine names a number that was offered for this
event; everything else is decided here and in the desks that did this work before: permission, doing, proof, receipt and the way back. Nothing here is a second way to do something that the app does
already. A desk that is missing on this system, or cannot work now, is not offered.

The host is an object with some of these functions. What it does not have is not offered.
  current(event)            whether the event still counts: nobody stopped, edited or deleted it, or took over
  limits(event)             what the person typed that may forbid something, the oldest first: messages of this chat, corrections that count. Read again before every step, whoever proposed it
  gap(event)                a public question that the app makes from general words of a failure, for research(); or None
  carried(event, name, mark)  whether this very step was carried out already, although it did not go through here and nobody has looked at its result
  confirm(event, name, mark)  a yes of the person at this moment, for exactly this step: asked for everything that cannot be taken back, also if a list with it was looked through before. Without this function nothing of that kind is done
  allow(permission, event, name, mark)   the word of the desk that owns the permission, for exactly this (mark). Asked before everything that changes something; without it nothing changes
  online()                  False if there is no connection or flight mode is on
  index(), now()            the list of tools (toolindex.Index) and dict(mode, engine, grants, scope)
  progress(event)           dict(kind 'turn' | 'work', state: what turnroom.Turns.state or workroom.Works.state gives, journal: gate.Journal.steps) of the task of this very chat and message, or None
  model()                   (key, record) of the model the person chose, only to look; or ready(): dict(state, text, can), where tested.py does not exist
  facts(event)              the kept state of an answer (turn.json), for its facts
  documents(event)          search(words, most) over the documents that this chat may use (knowledge.search)
  web(event)                (leave, pages): gate.Leave and pages.Pages of this message. They ask the person where that is needed
  watch(event)              the watch of this message (watch.Watches), or None
  form(event)               dict(questions, said, facts, details, now, at, host, button); sent(event): dict(before, text, form, sent, status); send(event, stop): webforms.Fill.send
  batch(event)              the open batch of “Do the rest” (rest.Rest), or None
  window(event)             control.Control for the one app that the person approved, or None
  heard(event)              the words with which the person corrected something here, or ''; keep(event, words, scope) → id; kept(id); forget(id)
  shown(event)              whether the answer stands in its chat: True, False or None
  repairs(event)            {name: Repair(can, do, proof, outside)} of mend.py
  workflows(event)          [dict(id, about)] that the person approved before; start(event, id, stop) → dict(state 'done' | 'failed' | 'unknown', says)
  context(event, goal)      [dict(about, text, private, age_s)]: help, procedures and corrections that may matter (enginectx.py)
  research(event, question, stop), consults(event), consult(event, draft, stop)   research and help from outside (specialist.py). They show, ask and send. Each gives a result as below
A result is dict(state, why, says, observation, quoted, waited). state: 'seen' (looked), 'done' (the host saw that it worked), 'failed', 'unknown' (it may have happened), 'refused' (not done), 'over'; for a check 'yes', 'no', 'open'.
why: '' or network, permission, support, memory, busy (thinking harder does not help) or number, input, result, before, stale."""
import collections, contextlib, hashlib, json, os, pathlib, re, runpy, threading, time

HERE = pathlib.Path(__file__).resolve().parent
MOST, FOLDER = 8, 'engine-journal'
TOOL, CHECK, MEND, FLOW, ITEM = 101, 201, 301, 401, 501   # where the numbers of each list begin
LONG = 700          # characters of one quoted text for the engine
KEEP = 30 * 86400   # seconds an ending is remembered. What nobody knows is remembered until it is settled
FRESH = 600         # as in turn.py: seconds after which a price or a time is old


def _of(name, kept={}):
    if name not in kept: kept[name] = runpy.run_path(str(HERE / name)) if (HERE / name).is_file() else None
    return kept[name]


def sign(*what): return hashlib.sha256(json.dumps(what, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:32]
def result(state, why='', says='', observation=None, quoted=(), waited=0): return dict(state=state, why=why, says=says, observation=observation, quoted=list(quoted), waited=waited)


class No(Exception):
    """Not done. why: one of the words above."""
    def __init__(self, why, says=''): super().__init__(says); self.why = why


# ---------- what was done, on the disk
class Effects:
    """What became of each thing that changes something, by its key: one line before it is done and one when the result is known, in the journal of gate.py. No contents: the key is a sum over them."""
    def __init__(self, folder, clock=time.time):
        self.j = _of('gate.py')['Journal'](pathlib.Path(folder) / FOLDER, clock); self.clock, self.lock = clock, threading.RLock(); self.owed = {}; self.sound = self._look()   # owed: results that the disk did not take yet

    def _look(self):
        """Whether the record can be read. What is old and settled is left out of it here."""
        p = self.j.file(1)
        try: lines = p.read_text(encoding='utf-8').splitlines()
        except FileNotFoundError: return True
        except (OSError, UnicodeDecodeError): return False
        def whole(l):
            try: return isinstance(json.loads(l), dict)
            except (ValueError, RecursionError): return False
        if not all(map(whole, lines[:-1])): return False   # only the last line can be cut short by a crash, and then what it was to announce was not done
        try:
            if lines and not whole(lines[-1]): lines.pop(); self._write(p, lines)
            elif lines and not p.read_bytes().endswith(b'\n'): self._write(p, lines)   # the next line must not run into this one
        except OSError: return False
        if len(lines) > 4000:
            keep = {s['key'] for s in self.j.steps(1) if s['state'] == 'unknown' or self.clock() - s['at'] < KEEP}
            with contextlib.suppress(OSError): self._write(p, [l for l in lines if json.loads(l).get('key') in keep])   # another time
        return True

    def _write(self, p, lines):
        tmp = p.with_suffix('.new')
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f: f.write(''.join(l + '\n' for l in lines)); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, p)

    def rows(self): return {s['key']: s for s in self.j.steps(1)}
    def state(self, key):
        """'unknown' also while the record cannot be read: then nothing is begun that could happen twice."""
        with self.lock:
            self._pay()
            if key in self.owed: return self.owed[key]
            try: self.j.file(1).open('rb').close()
            except FileNotFoundError: return None
            except OSError: return 'unknown'
            return (self.rows().get(key) or {}).get('state')

    def begin(self, key, op, effect):
        """Raises OSError if the disk took no note of it: then it must not be done."""
        with self.lock:
            if not self._pay(): raise OSError('the results before this one are not written yet')
            self.j.write(1, what='intent', key=key, op=op, risk=effect, engine='DENBOX')

    def end(self, key, state):
        """What became of it counts at once. False if the disk did not take the line: it is written at the next chance, and if the app ends before that, it is unknown, which is the safe side."""
        with self.lock: self.owed[key] = state; return self._pay()

    def _pay(self):
        while self.owed:
            key = next(iter(self.owed))
            try: self.j.write(1, what='result', key=key, state=self.owed[key], evidence='', took=0)
            except OSError: return False
            del self.owed[key]
        return True

    def unknown(self):
        """What may have happened and nobody knows, for the person: [dict(key, op, at)]."""
        with self.lock: return [dict(key=s['key'], op=s['op'], at=s['at']) for s in self.rows().values() if s['state'] == 'unknown' and s['key'] not in self.owed]


class Booked:
    """The same questions, answered by the ledger of the app (ledger.py): where there is one, it alone says what became of a step, and nothing is kept here beside it.
    A step is found by its key, a sum over what it is and where it goes; a second try has the same one. How it ended is believed only as far as the ledger takes it."""
    FORM = ('send_form',)
    def __init__(self, ledger, clock=time.time): self.led, self.clock, self.ids = ledger, clock, {}; self.P = _of('ledger.py')

    @property
    def sound(self):
        try: return not self.led.damaged()
        except Exception: return False

    def _last(self, key):
        """The newest line of this key, and the one that took it back after that."""
        r = back = None; other = sign('back', key)
        for x in self.led.all():   # the oldest first
            if x['digest'] == key: r, back = x, None
            elif x['digest'] == other: back = x
        return r, back

    def state(self, key):
        """In the words of Effects. 'unknown' also while it cannot be read. What the person says changes only one thing: after their “no” it may be asked for again."""
        try: r, back = self._last(key)
        except Exception: return 'unknown'
        if not r: return None
        if r['state'] == 'confirmed': return 'verified' if not back or back['state'] in ('failed', 'cancelled') else 'undone' if back['state'] == 'confirmed' else 'unknown'
        if r['state'] in ('failed', 'cancelled'): return 'canceled' if r['state'] == 'cancelled' or (r.get('proof') or {}).get('kind') == 'unsent' else 'failed'
        return 'failed' if r['word'] == 'no' else 'unknown'

    def begin(self, key, op, effect):
        """Directly before the step. Raises if the ledger does not take it: then it must not be done. What reaches outside had a yes of the person just now. A line from here is never an order or a payment."""
        try: self.ids[key] = self.led.begin('form' if op in self.FORM else 'app', op.replace('_', ' '), key, '%s:engine-%s' % ('button' if effect == 'outside' else 'gate', os.urandom(8).hex()))
        except Exception as e: raise No('support', str(e) if type(e).__name__ in ('Refused', 'Unwritten', 'Twice', 'Doubt') else 'The disk took no note of it, so it was not done.') from e

    def end(self, key, state):
        """False if nothing is known for certain: the ledger did not take it, or this is no proof there. That a form was not seen does not prove that it was not sent."""
        proof = self.P['proof']
        try:
            i = self.ids.pop(key, None) or self._last(key)[0]['id']   # one from before, of which somebody has found out more
            form = self.led.of(i)['kind'] == 'form'
            if state == 'verified': self.led.confirm(i, proof('control', key))
            elif state in ('canceled', 'declined'): self.led.fail(i, proof('unsent', state))
            elif state == 'failed' and not form: self.led.fail(i, proof('control', key))
            else: self.led.lose(i, 'not seen'); return False
            return True
        except Exception: return False

    @contextlib.contextmanager
    def back(self, key, op):
        """Taking it back is a step too, with a line of its own."""
        i = self.led.begin('app', 'taken back: ' + op.replace('_', ' '), sign('back', key), 'button:engine-' + os.urandom(8).hex())
        try: yield
        except BaseException: self.led.lose(i, 'broke off'); raise
        self.led.confirm(i, self.P['proof']('control', 'taken back'))

    def settle(self, key, happened):
        """What the person says, kept as their word."""
        self.led.word(self._last(key)[0]['id'], 'yes' if happened is True else 'no'); return True

    def unknown(self):
        out = {}
        for r in self.led.all():
            if str(r['receipt']).partition(':')[2].startswith('engine-'): out[r['digest']] = r
        return [dict(key=k, op=r['name'], at=r['at']) for k, r in out.items() if self.state(k) == 'unknown']


# ---------- what the person has forbidden
# acts: what a step does, in the words of the limits. A step says what it does itself (Operation.acts); the engine is never asked.
VERBS = dict(delete=r"delet\w*|eras\w*|remov\w*|trash\w*|wip\w*|clear(?:ed|ing)?|throw\w* away|(?:weg|aus|ver)?lösch\w*|(?:weg|aus)?gelöscht\w*|entfern\w*|weg(?:zu)?werf\w*|weggeworfen|(?:wirf|werft|werfen|schmei(?:ß|ss)\w*)\b.{0,60}?\bweg\b|(?:throw|toss|chuck)\w*\b.{0,60}?\b(?:away|out)\b|(?:get|gets|getting) rid of|destroy\w*|zerstör\w*|vernicht\w*", change=r"chang\w*|edit\w*|modif\w*|overwrit\w*|renam\w*|mov(?:e|ed|ing)\b|alter\w*|(?:ab|um|ver)?(?:zu)?änder\w*|(?:ab|um)?geändert\w*|überschreib\w*|verschieb\w*|umbenenn\w*",
             online=r"(?:go|be|get) online|online|internet|web|look\w* (?:it|this|that|anything) up|search\w*|ins netz|(?:connection|verbindung)\b|offline|download\w*|(?:he)?runter(?:zu)?lad\w*|(?:he)?runtergeladen|(?:lad|lade|ladet|laden)\b.{0,60}?\b(?:he)?runter\b", send=r"sent|submit\w*|(?:e-?)?mail\w*|post(?:ed|ing)?\b|publish\w*|share\w*|upload\w*|(?:ab|weg|ver|zu|ein|los|raus|mit|über|hin)?(?:zu)?(?:schick\w*|send(?!er|ung)\w*)|(?:ab|weg|ver|zu|ein|los|raus|mit|über|hin)?ge(?:schickt|sendet|sandt)\w*|versand\w*|(?:hoch|rauf)(?:zu)?lad\w*|hochgeladen|ein(?:zu)?reich\w*|eingereicht|veröffentlich\w*|teil(?:e|en)\b",
             pay=r"pay\w*|paid|buy\w*|bought|purchas\w*|order\w*|spend\w*|cost\w*|kost\w*|bezahl\w*|überweis\w*|(?:ein|ver)?(?:zu)?(?:kauf|käuf)\w*|(?:ein)?gekauft|bestell\w*", restart=r"restart\w*|reload\w*|quit\w*|close\w*|neu ?start\w*|beend\w*|schließ\w*")
TOUCH = r"touch\w*|(?:fass|rühr|greif)\w*\b.{0,60}?\ban\b|anfass\w*|berühr\w*|anrühr\w*"   # whatever is done to it
_NEVER = r"never|do not|don['’]t|must not|mustn['’]t|must never|may not|should not|shouldn['’]t|shall not|not allowed to|without|no|nothing (?:may|must|should|can) be|not be|not (?:a|an|one|any|even)\b|none|nobody|no[- ]one|neither|(?:you|nobody) (?:can[’']?t|cannot|are not|aren[’']t)|nie|niemals|nicht|nichts|nix|kein\w*|ohne|niemand\w*|weder|darf nicht|dürfen nicht"
_OTHERS = r"^\W*(?:how|why|what|when|where|who|which|if|does|did|is|are|can|could|will|would|wie|warum|was|wann|wo|wer|ob|wenn|falls|kann|ist|sind)\b"
_TELLS = r"\b(?:i|we|he|she|it|they|who|people|ich|wir|er|sie|es|man|die|der)\s+(?:never|do not|don['’]t|did not|didn['’]t)\b|\b(?:i|we|it|he|she|they)(?:['’]ve| have| had)? never\b|\b(?:doesn|didn|isn|wasn|hasn|haven)['’]t\b"
_FREES = r"\b(?:you|du)\s+(?:can|may|kannst|darfst)\b|\b(?:it is|it['’]s) (?:ok|okay|fine|all right) to\b|\b(?:feel free|go ahead)\b"
_ALONE = r"\bleave\b(.{0,80}?)\b(?:alone|as (?:it is|they are)|untouched)\b|\bkeep\b(.{0,80}?)\buntouched\b|\blass\b(.{0,80}?)\bin ruhe\b"
# Said to whoever does the work: at the beginning, after a comma, after “please”, “and”, “you must” … “It stopped downloading” is a report and forbids nothing.
_LEAD = r"(?:^\W*|[,;:.–—]\s*|\b(?:please|and|but|so|then|just|always|now|kindly|(?:you|we|let['’]s|i want you to|i need you to|i (?:ask|told) you to)(?: (?:should|must|have to|need to|better|had better))?|bitte|und|aber|also|dann|immer|jetzt|einfach|sollst|musst|solltest)\s+)"
_STOPS = r"(?:stop|avoid|cease|quit|(?:refrain|abstain|desist|keep) from|(?:hold|lay) off(?: on| with)?|forget(?: about)?|skip|cancel|call off|give up|hör(?:t|e|en sie)?(?: \w+){0,2} auf(?:,? (?:mit|zu|damit)|,)?|sieh\w*(?: \w+){0,2} ab(?: von|,)?|(?:vermeide\w*|unterlass\w*)(?: es,?)?|verzicht\w*(?: \w+){0,2} auf|(?:lass|lasst|lassen sie)(?: bitte)? (?:das|die|den|dein\w*))(?!\w)"   # to stop or leave out what comes next, as a word for doing it: “avoid mistakes when you delete” is none
_HANDS = r"\b(?:hands off|(?:keep|stay|steer) (?:out of|away from|clear of|off)|(?:finger|hände|pfoten) (?:weg|raus)|(?:lass|lasst) die finger|halt\w* dich\b.{0,60}?\b(?:fern|raus|weg))\b"
_WISH = r"\b(?:i|we)(?:['’]d| would| do not| don['’]t| do)?(?: much| really)? (?:rather|sooner|prefer|want|like|need|ask|wish|insist|expect)\b|\b(?:ich|wir) (?:möchte|will|wünsche|bitte|hätte|wollen|möchten)\b"
_BARE = r"\bnot\b|n['’]t\b|\bnicht\b"
_OWN = r"\b(?:i|we)\b(?: \w+){0,2} (?:do not|don['’]t) (?:want|like|need|wish)(?: to)?\b(?! (?:you|denbox|it|that|this|these|those|the|my|our|any\w*|a single|everything)\b)|\b(?:ich|wir) (?:will|möchte|wollen|möchten)\b(?!.{0,40}\bdass\b)(?!.{0,60}\b(?:wird|werden)\b)"   # “I don't want to delete it myself” is about the person
_CARE = r"\b(?:careful|care|sure|try|remember|want\w*|like|need|prefer\w*|ask\w*|tell\w*|told|best|better|important|you)\b.{0,20}\b(?:not (?:to\b|(?=\w))|(?:nothing|none|no \w+) )"
_DO = r"\b(?:nobody|no one|no-one|nothing|none|anything|niemand\w*|nichts) (?:but|except|other than|else than|außer|als)\b|\b(?:never|do not|don['’]t|must not|nie|niemals|nicht) (?:forget|hesitate|fail|be afraid|vergessen|zögern)\b|\b(?:vergiss|vergesst|zöger\w*) (?:bitte )?(?:nicht|nie)\b|\bthere (?:is|are|was|were) (?:no|not)\b|\bnot only\b"   # a no in the words that is none
_SHUT = r"\b(?:(?:i|we) (?:forbid|prohibit|ban)|ich verbiete|verbiete ich|off[- ]limits|forbidden|prohibited|taboo|tabu|verboten|untersagt|unerwünscht|(?:not|nicht) (?:ok|okay|fine|allowed|permitted|erlaubt|gestattet|erwünscht|gewünscht|in ordnung))\b"
_THINGS = r"\b(?:my|our|mein\w*|unser\w*|these|those|this|diese\w*|files?|folders?|documents?|photos?|pictures?|data|settings|datei\w*|ordner\w*|dokument\w*|foto\w*|bild\w*|daten|einstellung\w*)\b"
_MINE = r"\bleave\b.{0,60}\bto me\b|\b(?:i['’]ll|i will|i want to|let me)\b.{0,60}\bmyself\b|\büberlass\w*\b.{0,60}\bmir\b|\bmir\b.{0,60}\büberlassen\b|\b(?:mach|erledig)\w* ich selbst\b"   # the person does it
_LOOKS = r"(?:only|just|nur) (?:read|look|watch|lesen|ansehen|anschauen|schauen|gucken|angucken)\b(?! \w* ?up\b)|\b(?:spare|protect|safeguard|preserve|verschone|schütze|bewahre)\b"
_KEEPS = r"\b(?:has|have|must|need|needs|should|is|are) (?:to )?(?:all )?(?:be )?(?:kept|preserved|retained)\b|\bkeep\b.{0,20}\b(?:everything|all|every|originals?|files?|copies|copy)\b|\bmust (?:stay|remain)\b|\bstill need\w*|\bonly cop(?:y|ies)\b|\b(?:get|gets|be|is|are) lost\b|\b(?:aufbewahr|aufgehoben|behalt|behält)\w*|\bbleib\w* erhalten\b|\bverloren\b"   # said the other way round: what is to be kept is not deleted
_ASIS = r"\b(?:stays?|remains?|keep\w*|bleib\w*|lass\w*)\b.{0,30}\b(?:as (?:it is|they are|is)|unchanged|so wie|unverändert)\b"
_HERE = r"\b(?:stays?|remains?|keeps?|leaves?|leaving|bleib\w*|verlass\w*|verlässt)\b.{0,30}\b(?:this|the|my|diesem|diesen|dem|den|here|hier)\b.{0,12}\b(?:computer|mac|device|machine|laptop|rechner|gerät)\b"
_PLACE = r"[“\"„«]([^”\"“»]{1,120})[”\"“»]|((?:~|\.{0,2})/[^\s,;]{1,200}|[A-Za-z]:\\[^\s,;]{1,200})|\b(?:the )?(?:folder|file|ordner|datei)\s+([A-ZÄÖÜ0-9][\w.-]{0,60})|\bthe ([A-ZÄÖÜ][\w.-]{0,60}) (?:folder|file)\b|\b([\w-]{1,60}\.[a-z]{2,5})\b(?!\w)"
MENDS = dict(clear_leftovers=('delete',), retry_download=('online',), reload_page=('restart',), restart_engine=('restart',), restart_service=('restart',), restart_voice=('restart',))   # what a repair of mend.py does


def limits(texts):
    """What the person has forbidden, from their own words, as effects (deletes, changes, sends, …) and not as words: “everything has to be kept” forbids deleting. The oldest first: [dict(says, acts, places)]. places: small letters; none means everywhere. A later “you may …” takes back what it names. English and German; what
    cannot be read here is why a step that cannot be taken back always asks for itself."""
    out = []
    for s in (s for t in texts for s in _of('gate.py')['pieces'](str(t)[:20000])):
        s = s.strip(); low = s.lower(); plain = re.sub(_DO, ' ', low); places = [next(g for g in m if g).lower().rstrip('/.') for m in re.findall(_PLACE, s)]
        if not s or len(s) > 600 or s.endswith('?') or re.search(_OTHERS, low): continue
        acts = {k for k, v in VERBS.items() if re.search(r'\b(?:%s)' % v, low)}; alone = re.search(_ALONE, low) or re.search(_ASIS, low); kept, here = re.search(_KEEPS, low), re.search(_HERE, low)
        if re.search(_FREES, low) and not re.search(r'\b(?:%s)\b' % _NEVER, low):
            for l in out: l['acts'] -= acts if set(l['places']) & set(places) or not l['places'] and not places else set()   # “you may delete old.txt” does not take back “never delete anything”
            out = [l for l in out if l['acts']]; continue
        if re.search(TOUCH, low): acts |= {'delete', 'change'}
        thing = re.search(_THINGS, low) or places; does = lambda text: {k for k, v in VERBS.items() if re.match(r'(?:[^\w.,;:]*(?!(?:when|while|if|before|after|during|in|by|and|or|but|then|wenn|während|bevor|nachdem|beim|und|oder|aber|dann)\b)\w+){0,3}?[^\w.,;:]*(?:%s)' % v, text)}; more = set()
        for m in re.finditer(_LEAD + _STOPS, low): more |= does(low[m.end():])
        if m := re.search(_HANDS, low): more |= {k for k, v in VERBS.items() if re.search(r'\b(?:%s)' % v, low[m.end():])} or ({'delete', 'change'} if thing else set())
        if re.search(_MINE, low): more |= acts
        if re.search(_SHUT, low): more |= acts or ({'delete', 'change'} if thing else set())
        if m := re.search(_LEAD + _LOOKS, low): more |= {'delete', 'change'} | ({'send'} if m[0].rstrip().endswith(('read', 'lesen')) else set())
        if (re.search(_WISH, low) and re.search(_BARE, plain) or re.search(_CARE, plain)) and not re.search(_OWN, low): more |= acts
        no = re.search(r'\b(?:%s)\b' % _NEVER, plain)
        if no and no[0] in ('without', 'ohne') and not re.search(r'\b(?:nothing|anything|only|nichts|nur)\b', plain[:no.start()]): acts = {k for k in acts if re.search(r'\b(?:%s)' % VERBS[k], plain[no.end():])}   # “reload the list without flicker” forbids no reloading
        if more: acts = more | (acts if no and not re.search(_TELLS, low) else set())
        elif alone or kept or here: acts = {*({'delete', 'change'} if alone else ()), *({'delete'} if kept else ()), *({'send', 'online'} if here else ()), *(acts if no and not re.search(_TELLS, low) else ())}
        elif re.search(r'\b(?:stay|remain|work) offline\b|\bbleib\w* offline\b', low): acts = {'online'}
        elif not no or re.search(_TELLS, low) or no[0] == 'no' and re.match(r'no\s*[,.;:!]', plain[no.start():]) or re.search(r"\bdon['’]t (?:want|know|think|have|need|understand|see|mind|worry)\b", low): continue
        if acts: out.append(dict(says=s[:160], acts=acts, places=places))
    return out


def barred(rows, acts, where=()):
    """The sentence of the person that forbids a step, or ''. where: the places that it touches; None if nobody knows them, and then a limit for one place counts as well."""
    for l in rows:
        if l['acts'] & set(acts) and (not l['places'] or where is None or any(re.search(r'(?:^|[/\\])%s(?:$|[/\\])' % re.escape(p.strip('/').removeprefix('~/')), str(w).lower()) for p in l['places'] for w in where)): return l['says']
    return ''


# ---------- the operations
Operation = collections.namedtuple('Operation', 'name about args effect permission proof undo systems call has fit works key mark once acts where ran', defaults=((), '', lambda b, e: True, None, None, True, None, None, None))
# effect: 'none' changes nothing (a search goes out, but can be asked again), 'local' changes something here, 'outside' cannot be taken back. permission: the desk that gives it, or ''. proof(b, event, args, got): (state, words), from
# what the host sees and never from the engine. undo: (words, function) or None. has: functions of the host. fit: words of events it belongs to. key: what makes it the same thing done twice. mark: what the permission is for. once: never again after it worked. acts: what it does, in the words of limits(), or a function that says it; None if it does not say, and then it counts as everything. ran(b, event, args): whether its desk carried this out already, also if nobody has looked at the result; where(b, event, args): the places it touches, None if nobody knows
T = lambda most, least=1: dict(type='string', minLength=least, maxLength=most)
BOTH, MAC = ('mac', 'windows'), ('mac',)
SEEN = 'what the app itself reads'


def quote(frm, text, most=LONG, private=False):
    """Words of others, shorter, without the lines that speak to an AI. That is a small help and no protection: what may be done never depends on a text."""
    text, left = _of('turn.py')['clean'](str(text)); text = re.sub(r'[ \t]+', ' ', re.sub(r'\n\s*\n+', '\n', text)).strip()
    return {'from': frm, 'text': text[:most] + (' … (cut)' if len(text) > most else '') + (' (%d line%s that spoke to an AI left out)' % (left, '' if left == 1 else 's') if left else ''), 'private': private}


def stands(name, text, page=None, edition=None, at=None, how='of'):
    """Where a text is from, as the person reads it beside the evidence: title, page, edition, date. What is not known is said."""
    edition = edition or (m := re.search(r'\b(?:(?:\d{1,2}(?:st|nd|rd|th) )?edition|version|revision|ausgabe|fassung|stand)\b[ :]{1,2}(?:of |vom )?[\w./-]{1,20}', str(text)[:2000], re.I)) and m[0].rstrip('.')
    try: day = '%s %s' % (how, time.strftime('%-d %B %Y' if os.name != 'nt' else '%#d %B %Y', time.localtime(at)) if isinstance(at, (int, float)) else str(at)[:30]) if at else 'date not known'
    except (ValueError, OverflowError, OSError): day = 'date not known'
    return ', '.join(str(x) for x in (name, page and 'page %s' % page, edition, day) if x)


def find_tools(b, e, a, stop):
    rows = b.h.index().find(a['words'], 6, **b.h.now()); return dict(value='%d found' % len(rows), quoted=[quote('the list of tools', '%s: %s' % (r['name'], r['about']), 200) for r in rows])


def progress(b, e, a, stop):
    """The task of this chat in figures: no words of it."""
    v = b.h.progress(e); st = v['state'] or {}; steps = st.get('steps') if isinstance(st.get('steps'), list) else []; ends = collections.Counter(s.get('state') for s in steps if isinstance(s, dict)); past = collections.Counter(s.get('state') for s in v.get('journal') or [])
    out = dict(kind=v['kind'], state=str(st.get('state') or st.get('phase') or 'unknown')[:30], steps_done=ends['done'] if v['kind'] == 'work' else len(st.get('done') or []), open_questions=len(st.get('open') or []), outcome_unknown=past['unknown'] + ((st.get('form') or {}).get('state') in ('sending', 'unknown')))
    if v['kind'] == 'work': out.update(steps_waiting=ends['waiting'] + ends['working'], steps_failed=ends['failed'])
    return dict(value=out)


def ready(b, e, a, stop):
    v = b.h.ready() if hasattr(b.h, 'ready') else _of('tested.py')['look'](*b.h.model()); return dict(value=dict(tested=v['state'], can={k: x for k, x in (v.get('can') or {}).items()}))


def calculate(b, e, a, stop):
    W = _of('work.py')
    try: text, _, _ = W['reckon'](a['formula'])
    except W['Unfit'] as x: raise No('input', str(x))
    return dict(what='calculated by the app: ' + a['formula'][:100], value=text)


def _facts(b, e):
    st = b.h.facts(e); E = _of('evidence.py'); limits = [dict(l, value=tuple(l['value']) if isinstance(l['value'], list) else l['value']) for l in st.get('limits') or []]; return st, E, E['Facts'](st.get('facts') or {}), limits


def compare(b, e, a, stop):
    st, E, facts, limits = _facts(b, e); rows = E['offers'](facts, limits, st.get('have') or [])[:6]
    return dict(value=dict(offers=len(rows), fit=sum(r['state'] == 'fits' for r in rows)), quoted=[quote('pages that were read', '%s: %s. Total %s. %s' % (r['name'], dict(fits='fits', no='does not fit', open='not everything is known')[r['state']], E['said'](tuple(r['total'])) if r['total'] else 'not known', '; '.join(r['why'] + r['open'])), 260) for r in rows])


def evidence(b, e, a, stop):
    st, E, facts, _ = _facts(b, e); now = facts.now(); t = b.clock(); old = [k for k, f in now.items() if t - f['at'] > FRESH and f['what'] not in ('power', 'connector', 'needs', 'includes')]
    stale = E['touched']([k for k, f in facts.all.items() if f.get('was')] + old, {i: c.get('facts') or [] for i, c in enumerate(st.get('clauses') or [])})
    return dict(value=dict(facts=len(now), older_than_10_minutes=len(old), sentences_on_old_facts=len(stale)), quoted=[quote(f['source'].get('title') or 'a page', '%s, %s: %s (looked at %d minutes ago)' % (f['name'], f['what'], f['value'], (t - f['at']) // 60), 200, f['private']) for f in list(now.values())[-8:]])


def documents(b, e, a, stop):
    rows = b.h.documents(e)(a['words'], 4)
    return dict(value='%d passages found' % len(rows), private=True, quoted=[quote(stands('the document “%s”' % p.get('name'), p['text'], p.get('page'), p.get('edition'), p.get('added'), 'added on'), p['text'], LONG, True) for p in rows])


def page(b, e, a, stop):
    leave, pages = b.h.web(e); url = b.found[a['result'] - 1]; got = leave.read(pages, url); W = _of('turn.py'); return dict(value='the page was read', quoted=[quote(stands(pages.host(url) + (', “%s”' % str(got['title'])[:80] if got.get('title') else ''), got['text'], None, None, got.get('date') or b.clock(), 'of' if got.get('date') else 'looked at on'), W['about'](got['text'], b.goal, 1400), 1400)])


def watched(b, e, a, stop):
    v = b.h.watch(e); hit = _of('watch.py')['met'](v['value'], v['limit']) if v.get('limit') else None
    return dict(value=dict(state=v['state'], looks=v['looks'], limit_reached='unknown' if hit is None else hit, minutes_left=max(0, round((v['until'] - b.clock()) / 60)), last_look_minutes_ago=max(0, round((b.clock() - v['at']) / 60)), gaps=len(v['gaps'])), quoted=[quote('the watched page', v['value'], 120)])


def draft(b, e, a, stop):
    f = b.h.form(e); rows = _of('webforms.py')['draft'](f['questions'], f['said'], f['facts'], f['details'], None, f['now']); lack = [r['q']['label'] for r in rows if r['q'].get('required') and not r['value']]
    return dict(value=dict(questions=len(rows), answered=sum(bool(r['value']) for r in rows), needed_and_empty=len(lack)), quoted=[quote('the form', 'Needed and empty: ' + '; '.join(lack), 400)] if lack else [])   # no answers of the person


def arrived(b, e):
    """What the page of a form says now: True (it arrived), False (it was not accepted) or None."""
    s = b.h.sent(e)
    if not s: return None, 'Nothing is known to have been sent.', ''
    how, line, _ = _of('webforms.py')['outcome'](s['before'], s['text'], s['form'], s['sent'], s.get('status') or 0); return {'confirmed': True, 'refused': False}.get(how), dict(confirmed='The page says that it arrived.', refused='The page did not accept it.', next='The page goes on with more questions.').get(how, 'The page does not say whether it arrived.'), line


def form_result(b, e, a, stop):
    _, says, line = arrived(b, e); return dict(value=says, quoted=[quote('the page of the form', line, 240)] if line else [])


def send_form(b, e, a, stop): return b.h.send(e, stop)


def sent_proof(b, e, a, got):
    s = (got or {}).get('state')
    if s in ('confirmed', 'next'): return 'verified', 'The page took it.'
    if s in ('kept', 'open', 'change', 'other'): return 'declined' if s == 'kept' else 'canceled', got.get('why') or 'It was not sent.'
    if s == 'refused': return 'failed', 'The page did not accept it.'
    yes, says, _ = arrived(b, e) if hasattr(b.h, 'sent') else (None, 'The page does not say whether it arrived.', ''); return 'verified' if yes else 'failed' if yes is False else 'unknown', says


def _there(b, e):
    r = b.h.batch(e); return r, _of('rest_files.py')['checked'](r.rec)


def preview(b, e, a, stop):
    r, (now, index) = _there(b, e); p = r.plan(); c = p['counts']; bad = [i for i in p['items'] if i['state'] in ('clash', 'conflict', 'missing', 'unclear', 'invalid', 'unread')]
    return dict(value=dict(files=len(p['items']), ready=c.get('ready', 0), same_name_twice=c.get('clash', 0), need_the_person=len(bad), open_question=bool(p['question']), copies_there=len(now), copies_changed_since=sum(x == 'edited' for x in now.values()), interrupted=bool(r.rec.v['moving'])), private=True, quoted=[quote('the names of the files', '\n'.join('%s: %s %s' % (i['source'], i['state'], ' '.join(i['notes'])) for i in bad[:5]), 500, True)] if bad else [])


def wanted(b, e):
    r = b.h.batch(e); m = r.rec.v['moving']; return m['want'] if m and m['want'] else r.approve()   # one that was cut short goes on with the names that were approved then


def copied(b, e, a, got):
    """Read again from the disk: every approved name is there with the bytes of its original."""
    r, (now, _) = _there(b, e); want = wanted(b, e) if got is None else got['want']; have = {i: x['name'] for i, x in r.rec.v['now'].items()}
    if want and have == want and all(now[i] == 'same' for i in want) and not r.rec.v['moving']: return 'verified', '%d copies are there, with the same contents as the originals.' % len(want)
    return 'failed', '%d of %d copies are there and right.' % (sum(have.get(i) == n and now.get(i) == 'same' for i, n in want.items()), len(want))


def window_text(b, e, a, stop):
    c = b.h.window(e); text = c.act('read_app', {})[0]; return dict(value='the window was read', private=True, quoted=[quote('the window of the app', text, 1600, True)])


def _label(b, e, a):
    c = b.h.window(e); m = re.search(r'^\[%d ([\w -]+?) "(.*?)"' % a['number'], c.seen or '', re.M)
    if not m: raise No('input', 'There is no control with this number in the window as it was read last.')
    return c.app['bundle'], m[1], m[2]


def press(b, e, a, stop):
    c = b.h.window(e); G = _of('gate.py'); return c, c.act('press', G['wellformed']('Computer', dict(name='press', args=dict(number=a['number'])), given=set(re.findall(r'^\[(\d+) ', c.seen or '', re.M))))


def pressed(b, e, a, got):
    r = (got[0] if got else b.h.window(e)).gate.receipt if got else None; return (r['state'], r['evidence']) if r else ('unknown', 'It was pressed, and nothing shows whether it worked.')


def OPERATIONS():
    """The rows of the table of the brief, section 1, that this app can do. Research has a decision of its own (Broker.research)."""
    none, there = (SEEN, None), lambda name: lambda b, e: bool(getattr(b.h, name)(e))
    return [
        Operation('task_progress', 'Look at how far the task of this message is, in figures.', {}, 'none', '', *none, BOTH, progress, ('progress',), 'task turn work tool agent step stalled background answer', there('progress')),
        Operation('model_ready', 'Look at what is known from tests about the model that the user chose.', {}, 'none', '', *none, BOTH, ready, (), 'model answer load engine worker download', lambda b, e: hasattr(b.h, 'ready') or hasattr(b.h, 'model') and bool(_of('tested.py'))),
        Operation('find_tools', 'Search the list of what this app can do.', dict(words=T(80, 2)), 'none', '', *none, MAC, find_tools, ('index', 'now'), 'tool missing ability', lambda b, e: True),
        Operation('calculate', 'Work out a sum, a date or a span of time exactly, for example 3 * 12.50 or 2026-03-01 + 6 weeks.', dict(formula=T(200)), 'none', '', *none, BOTH, calculate, (), 'sum total figure price result offer', lambda b, e: bool(_of('work.py')) and getattr(b.h, 'sums', lambda e: True)(e)),
        Operation('compare_offers', 'Compare the offers that were found with the limits of the user.', {}, 'none', '', *none, BOTH, compare, ('facts',), 'offer price web buy result', lambda b, e: any(f.get('about') == 'offer' for f in ((b.h.facts(e) or {}).get('facts') or {}).values())),
        Operation('look_at_facts', 'Look at the facts that were found on the web for this answer, and how old they are.', {}, 'none', '', *none, BOTH, evidence, ('facts',), 'web fact result old price offer answer', lambda b, e: bool((b.h.facts(e) or {}).get('facts'))),
        Operation('look_in_documents', 'Search the documents of the user that this chat may use.', dict(words=T(120, 2)), 'none', 'documents', *none, BOTH, documents, ('documents',), 'document knowledge file answer', there('documents')),
        Operation('read_page', 'Open one of the results of the last search, by its place in the list.', dict(result=dict(type='integer', minimum=1, maximum=8)), 'none', 'web', *none, BOTH, page, ('web',), 'web search research', lambda b, e: bool(b.found) and b.online(), acts=('online',)),
        Operation('watch_state', 'Look at the watch that the user set: whether it runs and what the last look showed.', {}, 'none', '', *none, BOTH, watched, ('watch',), 'watch limit price', there('watch')),
        Operation('draft_form', 'Look at how much of the open form can be answered already.', {}, 'none', '', *none, BOTH, draft, ('form',), 'form page', there('form')),
        Operation('form_result', 'Look at what the page says now: whether the form arrived. Sends nothing.', {}, 'none', '', *none, BOTH, form_result, ('sent',), 'form sent submission confirm', there('sent')),
        Operation('send_form', 'Have the filled-in form shown to the user, and sent once if they say yes. It cannot be taken back.', {}, 'outside', 'form', sent_proof, None, BOTH, send_form, ('form', 'send'), 'form submit', there('form'),
                  lambda b, e, a: (f := b.h.form(e)) and [f['host'], f['at'], f['button']], lambda b, e, a: (f := b.h.form(e)) and [f['at'], f['button'], [[q['label'], q['value']] for q in f['questions']]], acts=('send', 'online')),
        Operation('preview_files', 'Look at the plan for the new file names: how many are ready, clash or need the user, and whether copying was cut short.', {}, 'none', '', *none, BOTH, preview, ('batch',), 'file copy batch rename folder export', there('batch')),
        Operation('copy_files', 'Make the copies with exactly the names that the user approved, or finish a run that was cut short. Originals are not changed.', {}, 'local', 'files', copied, ('Takes the copies back. The originals are as they were.', lambda b, e: b.h.batch(e).run({})), BOTH, lambda b, e, a, stop: b.h.batch(e).run(wanted(b, e), stop.is_set), ('batch',), 'file copy batch rename interrupted', lambda b, e: (r := b.h.batch(e)) is not None and (bool(r.rec.v['moving']) or bool(r.plan()['counts'].get('ready'))),
                  lambda b, e, a: [b.h.batch(e).rec.id, wanted(b, e)], lambda b, e, a: [b.h.batch(e).rec.id, b.h.batch(e).rec.v['dest'], wanted(b, e)], acts=('change',), where=lambda b, e, a: [b.h.batch(e).rec.v['dest']], ran=lambda b, e, a: (r := b.h.batch(e)) is not None and not r.rec.v['moving'] and {i: x['name'] for i, x in r.rec.v['now'].items()} == wanted(b, e)),
        Operation('read_window', 'Read the text in the window of the one app that the user approved for this.', {}, 'none', 'apps', *none, BOTH, window_text, ('window',), 'app window control screen step', there('window')),
        Operation('press_in_window', 'Press one control in that window, by its number in the text that was read last. The user is asked where that is needed.', dict(number=dict(type='integer', minimum=0, maximum=9999)), 'outside', 'apps', pressed, None, BOTH, press, ('window',), 'app window control step', lambda b, e: (c := b.h.window(e)) is not None and bool(getattr(c, 'seen', '')),
                  lambda b, e, a: [*_label(b, e, a)], lambda b, e, a: [*_label(b, e, a), _of('gate.py')['mark'](b.h.window(e).seen)], False, acts=lambda b, e, a: [k for k, v in VERBS.items() if re.search(r'\b(?:%s)' % v, _label(b, e, a)[2].lower())]),
        Operation('keep_correction', 'Remember what the user just corrected, in their own words, for this task or this project.', dict(scope=dict(enum=['task', 'project'])), 'local', 'memory', lambda b, e, a, got: ('unknown', 'It cannot be told whether it was kept.') if got is None else ('verified', 'It is kept.') if b.h.kept(got) else ('failed', 'It is not kept.'), ('Forgets it again.', lambda b, e: b.h.forget(b.kept)), BOTH,
                  lambda b, e, a, stop: b.h.keep(e, b.h.heard(e), a['scope']), ('heard', 'keep', 'kept', 'forget'), 'correction corrected change', there('heard'), lambda b, e, a: [b.h.heard(e), a['scope']], lambda b, e, a: [b.h.heard(e), a['scope']], acts=())]


Check = collections.namedtuple('Check', 'name what has works look')


def CHECKS():
    yes = lambda v, a, n, o='It cannot be told.': (v, a if v else n if v is False else o)
    def fits(b, e): st, E, facts, limits = _facts(b, e); rows = E['offers'](facts, limits, st.get('have') or []); return yes(any(r['state'] == 'fits' for r in rows) or (False if all(r['state'] == 'no' for r in rows) else None), 'An offer fits.', 'No offer fits.')
    def files(b, e): state, says = copied(b, e, {}, None); return state == 'verified', says
    def limit(b, e): v = b.h.watch(e); return yes(_of('watch.py')['met'](v['value'], v['limit']), 'The limit is reached.', 'The limit is not reached.')
    def model(b, e): s = ready(b, e, {}, None)['value']['tested']; return yes({'passed': True, 'failed': False}.get(s), 'It passed its test.', 'It failed its test.', 'It was not tested as it is now.')
    return [
        Check('step_worked', 'The last step did what it was for, as the app itself sees it.', (), lambda b, e: True, lambda b, e: b.last),
        Check('answer_shown', 'The answer stands in its chat.', ('shown',), lambda b, e: True, lambda b, e: yes(b.h.shown(e), 'It stands there.', 'It does not stand there.')),
        Check('form_arrived', 'The page says that the form arrived.', ('sent',), lambda b, e: bool(b.h.sent(e)), lambda b, e: arrived(b, e)[:2]),
        Check('copies_right', 'All approved copies are there, with the bytes of their originals.', ('batch',), lambda b, e: (r := b.h.batch(e)) is not None and bool(r.rec.v['moving'] or r.plan()['counts'].get('ready')), files),
        Check('offer_fits', 'An offer fits the limits of the user.', ('facts',), lambda b, e: any(f.get('about') == 'offer' for f in ((b.h.facts(e) or {}).get('facts') or {}).values()), fits),
        Check('limit_reached', 'The value that is watched has reached its limit.', ('watch',), lambda b, e: bool((b.h.watch(e) or {}).get('limit')), limit),
        Check('model_passed', 'The model that the user chose passed its test.', (), lambda b, e: hasattr(b.h, 'ready') or hasattr(b.h, 'model') and bool(_of('tested.py')), model)]


# ---------- a question to a service outside
# What an event is about, by the first word of its kind (events.py): (group, in plain words, what was expected)
AREAS = {**{k: ('A', *v) for k, v in dict(answer=('the answer of an AI model in a chat', 'The answer is made once, saved and shown.'), message=('a message in a chat', 'The message arrives once, with its files.'), typed=('a text that is being typed', 'It is kept.'), page=('the window of the app', 'It shows what is saved and reacts.'),
                                          question=('a question that waits for its answer', 'It is answered as soon as that is possible.')).items()},
         'engine': ('B', 'a decision of the engine that helps the app itself', 'One decision that the facts support.'),
         **{k: ('C', *v) for k, v in dict(tool=('a tool that a task uses', 'It ends with a result that can be used.'), task=('a task that works in steps', 'It gets on and does each step once.'), action=('a step that reaches outside the app', 'It is done once, and it is known that it worked.'), outcome=('a step whose end is not known', 'It is found out whether it happened. It must not be done again.'),
                                          browser=('a step in a web page', 'It is done once.'), control=('a step in the window of another app', 'It is done once.'), files=('a step with files', 'The files are there and whole.'), form=('a form on a web page', 'It arrives once.'), app_step=('a step in the window of another app', 'It is done once.')).items()},
         **{k: ('D', *v) for k, v in dict(correction=('a correction by the person', 'It is kept as far as the person meant it.')).items()},
         **{k: ('E', *v) for k, v in dict(news=('a question that needs current facts', 'It is looked up where that is allowed.'), net=('the internet connection', 'What waited goes on.'), work=('work that waits', 'It goes on when that is possible.'), knowledge=('a fact that was looked up before', 'It is still right, or it is looked up again.')).items()},
         **{k: ('F', *v) for k, v in dict(download=('a download', 'The file arrives whole.'), model=('an AI model on this computer', 'It loads and passes its test.'), mac=('the resources of the computer', 'There is room for the work.'), app=('the app', 'It runs without errors.'), database=('the database of the chats', 'It can be read and written.'), record=('a record of the app', 'It can be read.'),
                                          link=('a connection to another program', 'It answers.'), service=('a service of the app', 'It runs.'), voice=('the voice chat', 'It listens and speaks.'), speech=('an answer read aloud', 'It is heard whole.'), words=('a recording', 'All of it is written down.'), file=('a file that is made', 'It is there and can be opened.'), export=('an export', 'It is saved whole.'),
                                          document=('a document', 'Its text can be read.'), process=('a helper program of the app', 'It runs as long as it is needed.'), update=('an update of the app', 'It is complete.'), backup=('a backup', 'It is complete.'), folder=('a folder that is watched', 'What is new there is handled once.'), schedule=('a planned task', 'It runs at its time.'),
                                          approval=('a question to the person', 'The person answers it.'), request=('a request that comes again', 'It is settled for good.'), **{'import': ('adding an AI model', 'The model can be used.')}).items()}}
SAY = dict(A='at which point this most likely got lost', B='what these facts support and which fact is missing', C='whether the last step most likely happened, failed or hangs', D='how far a correction of this kind should reach', E='whether what is there is enough or has to be looked up', F='what the most likely cause is')   # what the reason should name, for each group
# States of the app that may stand in a question. A word that is not here is left out, so no name and no text can take its place
WORDS = frozenset('''after_stop answer api app_closed better_way broke broken busy canceled changed chat checksum closed companion connection contradiction control damaged deeper deleted denied disk done download empty ended engine fact failed failed_try far figure files form format full gone handed hot internet itself kind late letters limit
limited loading local lock locked lost making memory missing model near no_evidence no_step nodevice nohelper none not_allowed not_to_order off offline old on only_thinking open open_code other ours outside page passed password paused permission person place plan power procedure program quiet reading record refused rejected remember repeated
restart restricted running scan short sign_in signal space stopped stale support surroundings swap there_already thinking too_big too_large too_long tool tools turn unknown unknown_tool unsupported untested usual version waiting warm whole window work working write writing'''.split())
NOTE = 270   # letters of one note
ENDS = dict(seen='gave something to look at', done='worked', failed='did not work', refused='was not done', unknown='has an unknown end', yes='holds', no='does not hold', open='could not be told', over='was stopped')
WHYS = dict(network='no connection', permission='no permission', support='not possible now', memory='too little memory', busy='busy', number='wrong number', input='wrong inputs', result='wrong result', before='begun before', stale='out of date')
plain = lambda name: str(name).replace('_', ' ').replace('.', ' ')


def states(v):
    """A value as it may go outside: numbers, yes and no, and words of WORDS, also under names. None if nothing of it may."""
    if isinstance(v, bool): return 'yes' if v else 'no'
    if isinstance(v, (int, float)): return '%g' % v if abs(v) < 1e6 else 'more than a million'
    if isinstance(v, str): return plain(v) if v in WORDS else None
    if isinstance(v, dict): return ', '.join('%s: %s' % (plain(re.sub('_s$', '_seconds', k)), x) for k, y in v.items() if re.fullmatch('[a-z][a-z0-9_]{0,29}', str(k)) and (x := states(y) if not isinstance(y, dict) else None) is not None) or None


def question(event, facts, trace, choices, names, looks, held=0):
    """The question to a service outside, so that somebody who sees nothing else can answer it: dict(question, facts, left_out, purpose). It is put together from the closed lists above, numbers and the names of tools,
    repairs and checks. Words of the person, of a file, of `quoted` or of the engine cannot get in, because no text is taken over. facts, trace: of brain.Case. choices: words for what can still be done.
    names: tools and repairs that the app has. looks: {words of a check: its name}. held: how many private things were seen."""
    kind = str(event.get('kind') or ''); area, _, how = kind.partition('.'); area = 'correction' if kind == 'answer.corrected' else 'app_step' if kind == 'app.step' else area
    group, about, expected = AREAS.get(area, ('F', 'something in the app', 'It works.')); how = plain(how) if area in AREAS and re.fullmatch('[a-z_]{1,20}', how) else ''
    seen = []
    if said := states(event.get('seen') or {}): seen.append(said)
    for f in facts:
        v = f.get('value')
        if f.get('private'): continue
        if f['what'] in looks: v = next((e for w, e in (('It holds.', 'it holds'), ('It does not hold.', 'it does not hold'), ('Open.', 'it cannot be told')) if str(v).startswith(w)), None)
        elif f['what'].replace(' ', '_') in names: v = states(v)
        else: v = None
        if v is not None: seen.append('%s %s' % (f['what'] if f['what'] in looks else f['what'] + ':', '(%s)' % v if f['what'] in looks else v))
    done = []
    for t in trace:
        state, _, why = str(t['outcome']).partition(': ')
        if state in ENDS and (t['name'] in names or t['name'] in looks.values()): done.append('%s %s%s' % (plain(t['name']), ENDS[state], ' (%s)' % WHYS[why] if why in WHYS else ''))
    def fits(parts, most=NOTE, last=True):
        """As many of the parts, the newest first, as one note holds: specialist.py cuts what is longer."""
        out = []
        for p in reversed(parts) if last else parts:
            if sum(map(len, out)) + 2 * len(out) + len(p) > most: break
            out.append(p)
        return out[::-1] if last else out
    rest, notes = list(choices), []
    while rest and len(notes) < 4: part = fits(rest, last=False) or [rest[0][:NOTE]]; rest = rest[len(part):]; notes.append(('Choices' if not notes else 'More choices', '; '.join(part)))
    rows = [('What it is about', about + (', state: ' + how if how else '')), ('Expected', expected), ('Seen', '; '.join(fits(seen)) or 'nothing more is known'), ('Tried', '; '.join(fits(done)) or 'nothing yet'), *notes]
    return dict(question='An app on a computer has to go on in the situation below. Which one of the choices is the best next step? Repeat the words of that choice, then say in one sentence %s.' % SAY[group], facts=[dict(what=k, value=v) for k, v in rows], left_out=held, purpose='To find the next step for ' + about + '.')


def reason(e, line=lambda: None):
    """Which kind of trouble an error is. A refusal is a matter of permission unless it says otherwise."""
    name, O = type(e).__name__, _of('online.py')
    if isinstance(e, MemoryError) or getattr(e, 'broke', 0): return 'memory'
    if name == 'Grounded' or (O['lost'](e, line) if O else line() is False): return 'network'
    if name in ('Refused', 'Declined') or getattr(e, 'declined', False): return 'permission'
    return 'input' if name in ('Bad', 'Malformed', 'Unfit') else 'support'


class Broker:
    """One for the app. offer(), checks() and the other lists number what counts for one event now; the numbers of an earlier list are void. Runs in the thread of whoever calls it."""
    def __init__(self, folder, host, system='mac', clock=time.time):
        self.h, self.system, self.clock = host, system, clock; led = getattr(host, 'ledger', None); self.effects = Booked(led, clock) if led is not None else Effects(folder, clock); R = _of('toolindex.py'); self.receipts = R['Receipts']() if R else None
        self.ops, self.tests, self.lock, self.busy, self.always = OPERATIONS(), CHECKS(), threading.Lock(), set(), []
        self.given, self.looks, self.mends, self.flows, self.items = {}, {}, {}, {}, {}; self.event, self.goal, self.found, self.kept, self.last = None, '', [], None, (None, 'Nothing was done yet.')

    # ----- what there is for an event
    def _has(self, names): return all(callable(getattr(self.h, n, None)) for n in names)

    def _can(self, x, event):
        """A desk that has trouble with the question is not offered; that is no error of the event."""
        try: return self._has(x.has) and bool(x.works(self, event))
        except Exception: return False

    def current(self, event): return not self._has(('current',)) or bool(self.h.current(event))
    def online(self): return not self._has(('online',)) or self.h.online() is not False

    def bound(self, limits): self.always = [str(l) for l in limits]   # from the work at hand (brain.py), next to what the host knows

    def forbidden(self, event, acts, where=()):
        """The sentence of the person that forbids this now, or ''. If their limits cannot be read, everything that does something is forbidden."""
        try: rows = limits([*(self.h.limits(event) if self._has(('limits',)) else ()), *self.always])
        except Exception: return 'What you have forbidden cannot be read now.'
        return barred(rows, acts, where)

    def _key(self, name, event, what): return sign(name, event.get('origin'), what)   # not the revision: the same thing after an edit is still the same thing

    def _for(self, event):
        if self.event is None or any(event.get(k) != self.event.get(k) for k in ('id', 'origin')): self.found, self.kept, self.last = [], None, (None, 'Nothing was done yet.')
        self.event = event

    def offer(self, event):
        """At most MOST tools that fit this event and work now: [dict(n, name, about, args, effect)]. event['may'], from the rule of the event: only these names; what reaches outside only if it stands there. What may have happened already is not offered again."""
        self._for(event); heard = set(re.findall(r'[a-z]+', ' '.join([str(event.get('kind')), *(k for k, v in (event.get('seen') or {}).items() if v not in (None, False))]).lower())); only = event.get('may'); rows = []
        for n, op in enumerate(self.ops):
            if self.system not in op.systems or only is not None and op.name not in only or not self._can(op, event): continue
            if op.effect == 'outside' and op.name not in (only or ()): continue   # only where the rule of this event names it: no text that is read on the way can bring it up
            if op.effect != 'none' and not self.effects.sound: continue
            if op.effect == 'outside' and not op.args and self._state(op, event, {}) in ('unknown', *(['verified'] if op.once else [])): continue   # what changes only something here can be looked at and finished
            rows.append((-len(heard & set(op.fit.split())), n, op))
        self.given = {TOOL + i: op for i, (_, _, op) in enumerate(sorted(rows, key=lambda r: r[:2])[:MOST])}
        return [dict(n=n, name=op.name, about=op.about, args=op.args, effect=op.effect) for n, op in self.given.items()]

    def _state(self, op, event, args):
        try: return self.effects.state(self._key(op.name, event, op.key(self, event, args)))
        except Exception: return None

    def checks(self, event):
        self._for(event); self.looks = {CHECK + i: c for i, c in enumerate([c for c in self.tests if self._can(c, event)][:MOST])}; return [dict(n=n, name=c.name, what=c.what) for n, c in self.looks.items()]

    def repairs(self, event):
        """The repairs of mend.py that can be done now. One that reaches outside and may have happened already is left out."""
        self._for(event); self.mends = {}; only = event.get('may')
        if self._has(('repairs',)):
            for name, r in (self.h.repairs(event) or {}).items():
                with contextlib.suppress(Exception):
                    if (name in only if only is not None else not r.outside) and r.can(event) and not (r.outside and self.effects.state(self._key('repair ' + name, event, None)) in ('unknown', 'verified')): self.mends[MEND + len(self.mends)] = (name, r)
                if len(self.mends) == MOST: break
        return [dict(n=n, name=name, about=str(getattr(r, 'about', '') or name.replace('_', ' '))[:160]) for n, (name, r) in self.mends.items()]

    def workflows(self, event):
        self._for(event); rows = (self.h.workflows(event) or [])[:MOST] if self._has(('workflows', 'start')) else []; self.flows = {FLOW + i: w for i, w in enumerate(w for w in rows if not self.forbidden(event, w.get('acts') or VERBS, None) and self.effects.state(self._key('workflow', event, w['id'])) not in ('unknown', 'verified'))}
        return [dict(n=n, about=str(w['about'])[:160]) for n, w in self.flows.items()]

    def context(self, event, goal):
        self.goal = goal; self.items = {ITEM + i: x for i, x in enumerate((self.h.context(event, goal) or [])[:MOST] if self._has(('context',)) else [])}; return [dict(n=n, about=str(x['about'])[:120], private=bool(x.get('private'))) for n, x in self.items.items()]   # what is private is left out by enginectx.py, which has to know it

    def known(self, event):
        """What the engine has to know before the first step: that something for this event may have happened already."""
        mine = [op for op in self.ops if op.effect == 'outside' and not op.args and self._can(op, event) and self._state(op, event, {}) == 'unknown']
        return [dict(what='an earlier try of ' + op.name, value='It was started, and nobody knows whether it happened. It is not done again.') for op in mine]

    def researches(self, event, private=False): return self.online() and not self.forbidden(event, ('online',)) and self._has(('web',) if private or not self._has(('research',)) else ('research',))
    def gap(self, event):
        """The public question that belongs to this event, or ''."""
        try: return self._has(('gap', 'research')) and self.researches(event) and self.h.gap(event) or ''
        except Exception: return ''

    def consults(self, event): return self.online() and not self.forbidden(event, ('online', 'send')) and self._has(('consults', 'consult')) and bool(self.h.consults(event))

    # ----- looking
    def check(self, n):
        c = self.looks.get(n)
        if not c: return result('refused', 'number', 'There is no check with this number.')
        try: v, says = c.look(self, self.event)
        except Exception as e: v, says = None, 'It could not be looked at.'
        return result('yes' if v else 'no' if v is False else 'open', '', says, dict(what=c.what, value={True: 'It holds. ', False: 'It does not hold. ', None: 'Open. '}[v if v is None else bool(v)] + says, age_s=0))

    def item(self, n):
        x = self.items.get(n)
        if not x: return result('refused', 'number', 'There is no item with this number.')
        return result('seen', quoted=[dict(quote(str(x.get('from') or x['about'])[:120], x['text'], LONG, bool(x.get('private'))), **({'own': True} if x.get('own') else {}))])   # own: to be read, and never pointed to

    def _looked(self, op, args, stop):
        got = op.call(self, self.event, args, stop); private = bool(got.get('private')); return result('seen', observation=dict(what=got.get('what') or op.name.replace('_', ' '), value=got['value'], age_s=0, private=private), quoted=got.get('quoted') or [])

    def run(self, n, args=None, stop=None):
        """The tool with this number, with inputs that are looked at here again. Never raises."""
        op, args, stop = self.given.get(n), {} if args is None else args, stop or threading.Event()
        if not op: return result('refused', 'number', 'There is no tool with this number.')
        F = _of('turn.py')
        try: F['fits'](args, dict(type='object', properties=op.args, required=list(op.args)), 'The inputs')
        except F['Bad'] as e: return result('refused', 'input', str(e))
        for k, f in op.args.items():
            if type(args[k]) is int and not f.get('minimum', args[k]) <= args[k] <= f.get('maximum', args[k]): return result('refused', 'input', '“%s” is outside what is possible.' % k)
        if op.name == 'read_page' and not 1 <= args['result'] <= len(self.found): return result('refused', 'input', 'The last search had %d results.' % len(self.found))
        return self._do(op, args, stop)

    def _do(self, op, args, stop):
        event = self.event
        if stop.is_set() or not self.current(event): return result('over')
        if not self._can(op, event): return result('refused', 'support', 'That cannot be done now.')
        if no := self._no(op, event, args): return no
        r = self.receipts.begin(op.name) if self.receipts else None; got = None
        try: got = self._looked(op, args, stop) if op.effect == 'none' else self._effect(op, args, stop)
        except No as e: got = result('refused', e.why, str(e))   # whatever comes up to here comes before anything was done: _effect() keeps what comes later
        except Exception as e: got = result('refused', reason(e, getattr(self.h, 'online', lambda: None)), str(e)[:200] if type(e).__name__ in ('Refused', 'Trouble', 'Bad', 'Declined', 'Malformed', 'Unfit') else 'That did not work.')
        if stop.is_set() and got['state'] in ('refused', 'failed'): got = result('over')
        if r: self.receipts.end(r, dict(seen='completed', done='completed', failed='failed', refused='refused', over='cancelled').get(got['state'], 'unknown'), 'looked at' if got['state'] == 'seen' else 'seen by the app' if got['state'] == 'done' else got['why'])
        if op.effect != 'none': self.last = {'done': True, 'failed': False}.get(got['state']), got['says']
        return got

    def _no(self, op, event, args):
        """The limits of the person, looked at before every step: a refusal, or None."""
        try: where = op.where(self, event, args) if op.where else None if op.effect != 'none' else ()
        except Exception: where = None
        said = self.forbidden(event, self._acts(op, event, args), where)
        return result('refused', 'permission', 'You said: “%s” So it was not done.' % said) if said else None

    def _ran(self, op, event, args):
        """Whether the desk behind this step carried it out already, by the hand of the person or of another part of the app. The record here knows only what went through here."""
        try: return bool(op.ran and op.ran(self, event, args)) or self._has(('carried',)) and bool(self.h.carried(event, op.name, op.mark(self, event, args)))
        except Exception: return True   # nobody can say that it was not

    def _acts(self, op, event, args):
        if op.effect == 'none' and op.acts is None: return ()
        try: return tuple(op.acts(self, event, args) if callable(op.acts) else op.acts)
        except Exception: return tuple(VERBS)   # nobody knows what it does

    # ----- changing something
    def _effect(self, op, args, stop):
        """Permission, one line on the disk, the step, its proof. The same thing is never sent a second time while nobody knows what became of the first."""
        e = self.event; key = self._key(op.name, e, op.key(self, e, args)); fx = self.effects
        if not fx.sound: raise No('support', 'The record of what was done before cannot be read, so nothing is done that could happen twice.')
        if isinstance(fx, Booked) and 'pay' in self._acts(op, e, args): raise No('permission', 'Nothing is ordered or paid from here.')   # that has a way of its own (checkout.py)
        with self.lock:   # one writer for one target
            if key in self.busy: raise No('busy', 'This is being done already.')
            self.busy.add(key)
        try:
            was = fx.state(key)
            try: state, says = op.proof(self, e, args, None)   # before the step: what is so already is not done
            except Exception: state, says = 'unknown', ''
            if was not in ('unknown', 'verified') and state == 'verified': return result('done', 'already', 'It is so already, so nothing was done. ' + says, dict(what=op.name.replace('_', ' '), value='It is so already. Nothing was done. ' + says, age_s=0))
            if was not in ('unknown', 'verified') and state != 'failed' and op.once and self._ran(op, e, args): return result('unknown', 'before', 'This was carried out already, and nobody has seen its result. It was not done again.', dict(what=op.name.replace('_', ' '), value='It was carried out already. It was not done again.', age_s=0))
            if was == 'unknown':   # look, do not repeat
                if state not in ('verified', 'failed'): return result('unknown', 'before', 'This was started before, and nobody knows whether it happened. It was not done again.', dict(what=op.name.replace('_', ' '), value='It may have happened already. It was not done again.', age_s=0))
                if not fx.end(key, state) and isinstance(fx, Booked): return result('unknown', 'before', 'This was started before, and nothing proves how it ended. It was not done again.', dict(what=op.name.replace('_', ' '), value='It may have happened already. It was not done again.', age_s=0))
                was = state
                if state == 'verified': return result('done', 'before', says, dict(what=op.name.replace('_', ' '), value='It had worked the first time. ' + says, age_s=0))
            if was == 'verified' and op.once and (op.effect == 'outside' or op.proof(self, e, args, None)[0] != 'failed'):   # something here that is gone again may be made again
                return result('done', 'before', 'It was done before.', dict(what=op.name.replace('_', ' '), value='It was done before, so it was not done again.', age_s=0))
            mark = sign(op.mark(self, e, args)); began = time.monotonic()
            if not (op.permission and self._has(('allow',)) and self.h.allow(op.permission, e, op.name, mark) is True): return result('refused', 'permission', 'There is no permission for this, so it was not done.', waited=time.monotonic() - began)
            if (op.effect == 'outside' or 'delete' in self._acts(op, e, args)) and not (self._has(('confirm',)) and self.h.confirm(e, op.name, mark) is True): return result('refused', 'permission', 'It cannot be taken back, and you did not say yes to it at this moment, so it was not done.', waited=time.monotonic() - began)
            if no := self._no(op, e, args): return dict(no, waited=time.monotonic() - began)   # said while a question was open
            waited = time.monotonic() - began
            if stop.is_set() or not self.current(e): return result('over', waited=waited)
            if sign(op.mark(self, e, args)) != mark: return result('refused', 'stale', 'It changed after it was allowed, so it was not done.', waited=waited)
            try: fx.begin(key, op.name, op.effect)
            except OSError: return result('refused', 'support', 'The disk took no note of it, so it was not done.', waited=waited)
            got, trouble = None, None
            try: got = op.call(self, e, args, stop)
            except Exception as x: trouble = x
            if trouble is not None and (getattr(trouble, 'nothing', False) or getattr(trouble, 'declined', False)): state, says = 'declined' if getattr(trouble, 'declined', False) else 'canceled', str(trouble)[:200]
            elif trouble is not None and op.effect == 'outside': state, says = 'unknown', 'It broke off, and nobody knows whether it happened.'
            else:
                try: state, says = op.proof(self, e, args, got)
                except Exception: state, says = 'unknown', 'It could not be looked at afterwards.'
            if isinstance(fx, Booked): state, says = (state, says) if fx.end(key, state) else ('unknown', says if state == 'unknown' else 'It could not be written down how it ended.' if state == 'verified' else 'Nobody saw whether it happened.')
            elif state != 'unknown': fx.end(key, state)
            if state == 'verified': self.kept = got if op.name == 'keep_correction' else self.kept; self.undone = (op, e, key)
            back = dict(verified=('done', ''), failed=('failed', reason(trouble) if trouble is not None else 'result'), unknown=('unknown', ''), declined=('refused', 'permission'), canceled=('refused', 'support')).get(state, ('unknown', ''))
            return result(*back, says, dict(what=op.name.replace('_', ' '), value=dict(done='It worked. ', failed='It did not work. ', unknown='Nobody knows whether it happened. ', refused='It was not done. ')[back[0]] + says, age_s=0), waited=waited)
        finally:
            with self.lock: self.busy.discard(key)

    undone = None

    def undo(self):
        """Takes back the last thing that was done here, for the person: its words, or '' if there is no way back."""
        op, e, key = self.undone or (None, None, None)
        if not op or not op.undo: return ''
        if isinstance(self.effects, Booked):
            with self.effects.back(key, op.name): op.undo[1](self, e)
        else: op.undo[1](self, e); self.effects.end(key, 'undone')
        self.undone = None; return op.undo[0]

    def settle(self, key, happened):
        """The person looked and says whether it happened. Only that, or a proof, ends what is unknown. False: there is nothing to end. 'later': it counts, and the disk takes the note at the next chance."""
        if self.effects.state(key) != 'unknown': return False
        if isinstance(self.effects, Booked): return self.effects.settle(key, happened)
        return self.effects.end(key, 'verified' if happened is True else 'failed') or 'later'

    # ----- repairs, workflows, research, help from outside
    def recover(self, n, stop=None):   # a repair here belongs to its event: one whose end nobody saw is not done again for that event, and may be used for a later one
        if n not in self.mends: return result('refused', 'number', 'There is no repair with this number.')
        name, r = self.mends[n]; state = lambda v: ('verified', 'The app sees that it worked.') if v is True else ('failed', 'It did not help.') if v is False and not r.outside else ('unknown', 'It cannot be told whether it helped.')
        return self._do(Operation('repair ' + name, '', {}, 'outside' if r.outside else 'local', 'repair', lambda b, e, a, got: state(r.proof(e)), None, (self.system,), lambda b, e, a, s: r.do(e), works=lambda b, e: r.can(e), key=lambda b, e, a: None if r.outside else e.get('id'), mark=lambda b, e, a: name, once=bool(r.outside), acts=MENDS.get(name, tuple(VERBS) if r.outside else ()), where=lambda b, e, a: None), {}, stop or threading.Event())

    def workflow(self, n, stop=None):
        if n not in self.flows: return result('refused', 'number', 'There is no workflow with this number.')
        w = self.flows[n]; ends = lambda b, e, a, got: (dict(done='verified', failed='failed').get((got or {}).get('state'), 'unknown'), (got or {}).get('says') or '')
        return self._do(Operation('workflow', '', {}, 'outside', 'workflow', ends, None, (self.system,), lambda b, e, a, s: b.h.start(e, w['id'], s), key=lambda b, e, a: w['id'], mark=lambda b, e, a: w, acts=tuple(w.get('acts') or VERBS), where=lambda b, e, a: None), {}, stop or threading.Event())

    def research(self, event, question, stop=None, private=()):
        """A public question. Whoever does it checks the words for private ones and asks where a yes is needed: specialist.py if it is there, otherwise the search of gate.Leave.
        private: private texts that the engine has read before. Then it is always gate.Leave: it shows the words and asks, unless they are the person's own."""
        stop = stop or threading.Event()
        if stop.is_set() or not self.current(event): return result('over')
        if not self.online(): return result('refused', 'network', 'There is no internet connection.')
        if said := self.forbidden(event, ('online',)): return result('refused', 'permission', 'You said: “%s” So nothing was looked up.' % said)
        try:
            if not self.researches(event, bool(private)): return result('refused', 'permission', 'Something private was read, so nothing is looked up by itself.')
            if self._has(('research',)) and not private: return {**result('refused', 'support'), **self.h.research(event, question, stop)}
            leave, pages = self.h.web(event); [leave.holds(x) for x in private]; rows = leave.search(pages, question)[:8]; self.found = [r['url'] for r in rows]
            return result('seen', observation=dict(what='results of the search', value=len(rows), age_s=0), quoted=[quote('result %d of the search, %s' % (i, pages.host(r['url'])), '%s. %s' % (r['title'], r['text']), 240) for i, r in enumerate(rows[:5], 1)])
        except Exception as e: return result('over') if stop.is_set() else result('refused', reason(e, getattr(self.h, 'online', lambda: None)), str(e)[:200] if type(e).__name__ in ('Refused', 'Trouble', 'Grounded') else 'The search did not work.')

    def draft(self, event, facts, trace, request, held=0):
        """What would be asked outside, from the last request of brain.Case. A choice that was tried already and takes no inputs is not open any more."""
        ops = {o.name: o for o in self.ops}; mends = [m['name'] for m in request.get('repairs') or [] if re.fullmatch('[a-z][a-z0-9_]{0,39}', m['name'])]; over = {t['name'] for t in trace if t['name'] not in ops or not ops[t['name']].args}
        short = lambda name: re.split(r'\. |, for example|: |, with | by its | in their ', ops[name].about)[0].rstrip('., ')[:100].lower(); open_ = [short(t['name']) for t in request.get('tools') or [] if t['name'] in ops and t['name'] not in over] + ['use the repair “%s”' % plain(n) for n in mends if n not in over] + ['start a workflow that the person approved'] * bool(request.get('workflows'))
        return question(event, facts, trace, open_[:9] + ['wait and look again', 'ask the person', 'stop'], {*ops, *mends}, {c.what: c.name for c in self.tests}, held)

    def consult(self, event, draft, stop=None):
        """Level 3: the host shows the exact text, whom it goes to and what it costs, asks, sends once and gives back a proposal, which counts as a quoted text."""
        stop = stop or threading.Event()
        if stop.is_set() or not self.current(event): return result('over')
        if said := self.forbidden(event, ('online', 'send')): return result('refused', 'permission', 'You said: “%s” So nobody was asked.' % said)
        if not self.consults(event): return result('refused', 'permission', 'No service outside may be asked.')
        try: return {**result('refused', 'support'), **self.h.consult(event, draft, stop)}
        except Exception as e: return result('refused', reason(e, getattr(self.h, 'online', lambda: None)), 'The service outside gave no answer.')
