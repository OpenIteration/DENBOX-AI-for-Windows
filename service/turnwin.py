"""Ordinary messages that need something current, on Windows (docs/CHAT_AGENT.md). upstream's Mac modules do the work (turnroom.py, turn.py, gate.py, watch.py, webforms.py); this gives them
what is different here: the one model of answers.py, the first thread of the service, the window for pages, and the keys of Windows.

One thing at a time: while a message is looked up, `Lookup` stands in answers.job, so no other answer begins, and Stop, sleep and the end reach it like an answer."""
import base64, json, os, pathlib, queue, re, runpy, sqlite3, sys, threading, traceback, types, urllib.parse

import answers, backends, contract, engine, files, flight, folder, guard, linkedwin, macparts, memory, nearby, offline, orders, places, restdesk, tabwin, vault

# macparts changes how these are loaded
AGENTS, ROOM, BROWSE, PUBLIC, SAID, SEARCH, PAGE, ROBOTS = (runpy.run_path(str(macparts.HERE / n)) for n in ('agent.py', 'turnroom.py', 'browse.py', 'publicweb.py', 'said.py', 'searchers.py', 'searchpage.py', 'robots.py'))
TURN, GATE, WORK = ROOM['TURN'], ROOM['WORK']['GATE'], ROOM['WORK']
OFFLINE = {begins + why for begins, whys in (('Nothing could be looked up: ', ('there is no internet connection', 'flight mode is on')), ('Es ließ sich nichts nachsehen: ', ('es gibt keine Internetverbindung', 'der Flugmodus ist an'))) for why in whys}   # as turn.py writes it, in both languages
INTENT, TRUTH = TURN['INTENT'], TURN['TRUTH']   # what a message wants, and what may be said about what was done
SLOW = 8        # seconds that a stopped lookup may take to end before the PC sleeps or the app closes
LOST = 'This could not be looked up. Send the message again.'
SLIGHT = 10 ** 9   # bytes: a model file below that is asked what a message wants only if a word of the message, or something open, speaks for more than an answer. Qwen3 0.6B sent plain questions away to be looked up
WITH = 'FILES came with the message. They are read for the answer.'
BESIDE = 'DENBOX AI on Windows cannot show files beside the chat yet. “%s” is kept with its message.'
HELD = 'Held, because your message may mean that this is not to go on. Press Stop to end it, or Resume to go on.'
THERE = 'The panel in the message above has the button for that. A message does not press it.'


FEELS = re.compile(r"(?is)(?:i['’ ]?a?m|i feel|i['’]?ve been)(?: feeling)?(?: (?:so|very|really|just|quite|too|a bit|a little|still|pretty|always))*"
                   r" (?:sad|happy|tired|lonely|bored|stressed|anxious|nervous|afraid|scared|angry|upset|down|depressed|exhausted|worried|proud|excited|ashamed|jealous|hurt|heartbroken|overwhelmed|unhappy|glad|sorry|lost)\b"
                   r"(?!.*(?:\?|\b(?:look|find|check|search|get|show|tell|need|want|give|how|what|when|where|which|who|weather|price|news|buy|order)\b)).{0,120}")   # “I am so sad today” asks for nothing: no question to the model first, which takes long on a PC without a graphics card


LINK = re.compile(r'https?://[^\s<>"“”)\]]+')
BACK = re.compile(r"(?i)\b(?:it|its|that|this|these|those|they|them|their|there|ones?|others?|another|first|second|third|last|instead|compared?|than|also|again|both|same|else|too|and|or|das|dies\w*|dort|ander\w*|auch|beide\w*|vergleich\w*|als|und|oder)\b")


DIGITS = re.compile(r'(?i)(?:calculate|evaluate|run python|compute)[: ]+([0-9+*%/.() -]{1,250})')
CALC = None


def worked(q):
    """The answer to a message that is only a sum, a conversion or a question for the day or the time, or None: the calculator and the clock of this PC know it, and no model has to guess."""
    global CALC
    CALC = CALC or runpy.run_path(str(macparts.HERE / 'calc.py')); m = DIGITS.fullmatch(q.strip()); plain = CALC['answer'](m[1]) if m else None
    return plain if plain and plain[-1].isdigit() else CALC['said'](q) or plain   # after “calculate” the bare number, to be copied


def slight(entry):
    """Whether the chosen model is so small that it cannot be trusted to sort a message in which nothing speaks for a way."""
    try: return os.path.getsize(entry['path']) < SLIGHT
    except (KeyError, OSError): return False   # another program has it, or it is gone: then loading it says so


def elsewhere(q, kept):
    """Whether a message names a page of its own and nothing in it points back: then it begins something new, and a small model is not asked whether it goes on with the findings before."""
    links = LINK.findall(q); site = lambda a: re.sub(r'^www\.', '', (urllib.parse.urlsplit(a).hostname or '').lower())
    try: known = {site(x['url']) for x in kept.get('refs', {}).values() if x.get('url')} | {site(f['source']['url']) for f in kept.get('facts', {}).values() if f['source'].get('url')}; return bool(links) and not BACK.search(LINK.sub(' ', q)) and not known & {site(a) for a in links}
    except ValueError: return False   # no address after all


class Problem(Exception):
    """Something the person can read."""


def said(e):
    """Only the kind and the place of an error: never a text, an address or a name."""
    place = traceback.extract_tb(e.__traceback__)[-1] if e.__traceback__ else None
    print('lookup:', type(e).__name__, f'at {pathlib.Path(place.filename).name}:{place.lineno}' if place else '', file=sys.stderr, flush=True)


# what the modules would write into the log is the text of an error, and that can hold an address
QUIET = types.SimpleNamespace(print_exc=lambda *a, **k: said(sys.exc_info()[1]), format_exc=lambda *a, **k: type(sys.exc_info()[1]).__name__, extract_tb=traceback.extract_tb)


class Mind:
    """The model of the open chat for turnroom.py: ask() and close(). It is the one that answers.py keeps loaded, and only its thread touches it."""
    def __init__(self, answers_, path, context, stop):
        self.answers, self.path, self.context, self.halt, self.model, self.closed = answers_, path, context, stop, None, False

    def ask(self, messages, limit, form=None, images=()):
        done = queue.SimpleQueue()
        self.answers.loaded.do(lambda: done.put(self.said(messages, limit, form)))
        sent = False
        while True:
            try: out = done.get(timeout=.1)
            except queue.Empty:
                if (self.halt.is_set() or self.closed) and not sent: sent = self.end()
                continue
            if isinstance(out, Exception): raise out
            return out

    def end(self):
        """Ends what the model is writing. One that is still loading ends with it; one that is loaded stays."""
        m = self.model
        if not m: return False
        if not m.stop(): m.close()
        return True

    def said(self, messages, limit, form):
        """On the thread of the model."""
        loaded, again = self.answers.loaded, False
        limit = min(limit, self.context // 3)
        while True:
            if self.halt.is_set() or self.closed: return GATE['Refused']('Stopped.')
            text, cut, new = '', False, False
            try:
                self.model = guard.Model(self.path, self.context)
                self.model, new = loaded.get(self.path, self.context, lambda t: None, self.model)
                for s in self.model.stream(self.fits(messages, limit), limit, False, **({} if form is None else dict(schema=form))):
                    if s.total: continue
                    if not s.thought: text += s.text
                    cut = cut or bool(s.cut)
                return dict(said=contract.mended(text), cut=cut)
            except engine.Stopped: return GATE['Refused']('Stopped.')
            except engine.TooLong: return GATE['Refused']('That was too much text for this model at once. Ask about one page or one thing, or choose a larger model.')
            except (engine.EngineError, places.Refused) as e:
                loaded.unload()
                if new or again or isinstance(e, places.Refused) or not self.answers.keeper.spend(): return GATE['Refused'](str(e))
                again = True   # the engine had ended while nobody asked it anything: once more with a new one
            except Exception as e:
                said(e); loaded.unload()
                return WORK['Gone']('The model engine failed.')
            finally:
                if self.model is loaded.model and self.model and not self.model.alive(): loaded.unload()

    def fits(self, messages, limit):
        """The same messages, with the end of the longest list or text in the data left out when all of it is more than the model can take in at once."""
        size = lambda ms: sum(answers.attach.tokens(m['content']) + 8 for m in ms)
        most = self.context - limit - 60
        while size(messages) > most:
            at = max(range(len(messages)), key=lambda n: len(messages[n]['content']) if messages[n]['role'] == 'user' else 0)
            try: data = json.loads(messages[at]['content']); assert isinstance(data, dict)
            except (ValueError, AssertionError): break
            key = max((k for k, v in data.items() if isinstance(v, (str, list)) and k != 'message'), key=lambda k: len(json.dumps(data[k])), default=None)
            if not key or len(json.dumps(data[key])) < 400: break
            v = data[key]; data[key] = v[:len(v) * 3 // 4]
            messages = [*messages[:at], dict(messages[at], content=json.dumps(data, ensure_ascii=False)), *messages[at + 1:]]
        return messages

    def close(self): self.closed = True


def unseen(run, state):
    """The words of a message that was answered without the internet, because there was no connection. Otherwise ''."""
    return run['task'] if state not in ('stopped', 'failed') and OFFLINE.intersection(((run.get('stats') or {}).get('chat') or {}).get('open', ())) else ''


class Lookup:
    """What stands in answers.job while a message is looked up."""
    temp, yes = False, None
    reader = types.SimpleNamespace(stop=lambda: None)

    def __init__(self, chat, room, turn): self.linked, self.room, self.turn, self.stopped, self.over, self.model = chat, room, turn, False, threading.Event(), self
    def stop(self): self.stopped = True; self.linked.agent.stop()
    close = stop   # answers.rest() ends the model of a job by this


class Keys:
    """The key of the Secure Folder, in the Windows Credential Manager beside no other."""
    def __init__(self): self.vault = vault.Vault('DENBOX AI Secure Folder')
    def get(self): return self.vault.get('key')
    def set(self, text): self.vault.put('key', text)
    def delete(self): self.vault.drop('key')


class Sealed:
    """Encrypts and signs with Windows itself (DPAPI): for this person on this PC, and only together with the key of the folder."""
    def __init__(self, key): self.key = key

    def _do(self, name, data, nonce, mark):
        import ctypes
        from ctypes import wintypes as w
        class Blob(ctypes.Structure): _fields_ = [('size', w.DWORD), ('data', ctypes.c_void_p)]
        def blob(raw): b = ctypes.create_string_buffer(raw, max(len(raw), 1)); kept.append(b); return Blob(len(raw), ctypes.addressof(b))
        kept, out, here = [], Blob(), ctypes.WinDLL('kernel32', use_last_error=True)
        do = getattr(ctypes.WinDLL('crypt32', use_last_error=True), name)
        do.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, w.DWORD, ctypes.POINTER(Blob)]
        if not do(ctypes.byref(blob(data)), None, ctypes.byref(blob(self.key + nonce + mark)), None, None, 1, ctypes.byref(out)): raise OSError(ctypes.get_last_error(), 'Windows did not do it.')   # 1: never a window
        try: return ctypes.string_at(out.data, out.size)
        finally: here.LocalFree.argtypes = [ctypes.c_void_p]; here.LocalFree(out.data)

    def encrypt(self, nonce, data, mark): return self._do('CryptProtectData', data, nonce, mark)
    def decrypt(self, nonce, data, mark): return self._do('CryptUnprotectData', data, nonce, mark)


class Folder(folder.Folder):
    def _aes(self, key): return Sealed(key)


class Chat:
    """Between the service and the shared modules. Everything but Mind.said and the thread of a turn runs on the first thread."""
    def __init__(self, store, later, answers_, desk, web=None, window=None, line=None, keys=None, show=None, tab=None, robots=None, book=None, around=None):
        """`book`: the record of what became of every step (ledgerwin.py). around(message): what is known of this PC (nearwin.py). The seven before them are for tests. show: draws a page of the browser window for the person. tab: more for the shared tab of tabwin.py. robots: who knows the rules of a site for programs."""
        self.store, self.later, self.answers, self.desk = store, later, answers_, desk
        self.closed, self.first, self.resting, self.offers, self.queued, self.over = False, threading.get_ident(), False, {}, None, queue.SimpleQueue()
        AGENTS['Agent'].start.__globals__['traceback'] = ROOM['Turns'].start.__globals__['traceback'] = QUIET
        TURN['LATER']['Watches'].start.__globals__['traceback'] = tabwin.DESK['Desk'].changed.__globals__['traceback'] = QUIET
        self.agent = AGENTS['Agent'](store.db, types.SimpleNamespace(root=None, unsaved=0), self.emit, Problem, onmain=self.onmain, far={}, gate=GATE['Gate'], journal=GATE['Journal'](), ledger=book)
        self.book, self.around, self.keys = book, around or (lambda message: {}), keys
        self.task, self.rests, self.running, self.leave, self.hold = lambda turn, text: [], lambda turn: [], lambda: None, lambda turn: [], lambda: []   # of the service. hold: pauses the task in such a window. task, rests: open the panel for a window of another program, or for “do the rest”, in this message. running(): the task in such a window. leave: closes the panel of a message
        def shut(): self.closed or self.emit(dict(agent=dict(folder='closed')))   # the page stops showing what was in it
        self.safe = Folder(pathlib.Path('secure').resolve(), self, lambda reason: True, told=shut) if keys is None else folder.Folder(pathlib.Path('secure').resolve(), keys, lambda reason: True, told=shut)   # no question who is there: Windows has asked that when the person signed in, and the page says so
        self.tab = tabwin.Desk(told=lambda v: self.emit(dict(agent=dict(tab=v))), grounded=lambda: bool(flight.refused('D4')), reveal=lambda p: self.queued.append(dict(tabFolder=1)), **(dict(ledger=book) | (tab or {})))   # one tab of the person's own browser; nothing of it is there before a browser was allowed
        robots = robots or ROBOTS['Robots']()
        web, window = web or (lambda: PUBLIC['Web'](SEARCH['chosen']({}, standard=PUBLIC['SERVICES'], page=PAGE['service'](robots)))), window or (lambda: BROWSE['Window'](self.pressed, quiet=True))
        self.turns = ROOM['Turns'](self.agent, AGENTS, web, window, BROWSE, lambda: store.prefs, store.setting, self.link, model=self.mind, grounded=lambda: bool(flight.refused('D4')), folder=self.safe, desk=self.tab, robots=robots, **(dict(line=line) if line else {}))
        self.turns.mac, self.turns.truth = self.beside, self.truthsee
        for run, turn in store.runs().items():   # what was under way when the app ended is told in its message
            row = store.db.execute("select id from turns where id=? and (response is null or response like 'Interrupted.%')", (turn,)).fetchone()
            if row and (one := self.agent.one(run)): self.write(row[0], one['answer'] or 'DENBOX AI closed before this message was answered.', dict(run=run, mode=one['mode'], state='interrupted', steps=len(one['steps']), noted=AGENTS['noted'](one['mode'], 'interrupted', one['steps'], [])))

    # the key store, opened only when the folder is used: folder.py calls these
    def get(self): return Keys().get()
    def set(self, text): Keys().set(text)
    def delete(self): Keys().delete()

    # ---- threads
    def onmain(self, do):
        """Does something on the first thread and gives what it returns. While the app closes nothing more is done there."""
        if threading.get_ident() == self.first: return do()
        done = queue.SimpleQueue()
        def run():
            try: done.put((do(), None))
            except Exception as e: done.put((None, e))
            return []
        self.later(run)
        while True:
            try: v, e = done.get(timeout=.1)
            except queue.Empty:
                if self.resting: raise Problem('Stopped.')
                continue
            if e: raise e
            return v

    def emit(self, page):
        """What the agent has to say, from any thread."""
        ended = (page.get('agent') or {}).get('ended')
        if ended: self.over.put(ended); return self.later(self.ends_now)
        if threading.get_ident() == self.first and self.queued is not None: return self.queued.extend(self.shown(page))
        self.later(lambda: self.shown(page))

    def live(self, v):
        """The steps of a run that is under way. Of a message that is looked up they are sentences of the program; whatever a model said goes out on the one way, as far as the record bears it."""
        steps = v.get('steps') or []
        if not v.get('stream') and not any(isinstance(x, dict) and x.get('said') for x in steps): return v
        see = self.truthsee((self.agent.run or {}).get('turn'))
        return dict(v, stream=answers.out(v.get('stream') or '', see, False, True), steps=[dict(x, said=answers.out(x['said'], see, True, True)) if isinstance(x, dict) and x.get('said') else x for x in steps])

    def shown(self, page):
        """The pages for it. Something that was waited for has happened: the message shows it, and a line says it in any chat. The host calls from the taskbar if another program is in front (MainWindow.Heard)."""
        agent = page.get('agent') or {}; news = agent.get('news')
        if agent.get('live'): page = dict(page, agent=dict(agent, live=self.live(agent['live'])))
        return [page, dict(notice=news)] if news else [page]

    def pressed(self, event):
        """“Stop Agent” in the window for pages. It comes on the thread that listens to that window."""
        def halt(): self.agent.stop(); return []
        if event == 'stop': self.later(halt)

    def pages(self, do):
        """Runs `do` on the first thread, and returns what was emitted meanwhile, in its order."""
        was, self.queued = self.queued, []
        try: v = do(); return v, self.queued
        finally: self.queued = was

    # ---- the way of a message
    def mind(self, stop, tell, born): return Mind(self.answers, *self.using, stop)

    def beside(self, room, text):
        """What is known of this PC for a message, with what its words speak for (turnroom.py, situation)."""
        if room != self.store.current: return {}
        last = self.store.db.execute('select stats from turns where room=? and response is not null order by slot desc,id desc limit 1', (room,)).fetchone(); does = bool(orders.meant(text))
        return dict(self.around(text), hints=['act'] if does else [], sure='rest' if restdesk.wanted(text, bool(last) and not str(last[0] or '').startswith('{"rest"')) else 'act' if does and orders.certain(text) else '')   # after an ordinary answer “do the rest” means that answer

    def situation(self, q, at, past, **how):
        """turnroom.py, situation: what stands around this message, and what stands behind each thing in it."""
        s, ids = self.turns.situation(self.store.current, at, q, past, **how); return s, ids, (ids.get('findings') or {}).get('kept')

    def lookup(self, q, turn, slot, entry, context, chosen, plain):
        """How answers.py goes on with a message, or None if it is answered as always. `say`: the answer of DENBOX AI itself. `reading`: what it wants is settled. `situation`: the model is asked that first.
        `closed`: nothing is looked up for it afterwards either."""
        if plain: return None
        if not chosen and (say := worked(q)): return dict(closed=1, say=say)   # also when the message is answered again
        store, no = self.store, dict(closed=1, files=bool(chosen))
        at = (store.db.execute('select slot from turns where id=?', (turn,)).fetchone() or (slot,))[0]   # this message is stored already, and is none of the answers before it
        past = [(self.answers.words.show(a), self.answers.words.show(b or ''), *c) for a, b, *c in store.past(at)]
        never, hidden, unable = store.prefs.get('chat.web') == 'Never', self.answers.temporary(store.current), 'path' not in entry
        shut = never or hidden or unable
        if shut:
            say = '' if chosen else TURN['unseen'](q, 'never' if never else 'hidden' if hidden else 'unable') or (TURN['outside'](q, [a for a, *_ in past]) if hidden else '')
            if say: return dict(no, say=say)
            if unable: return dict(no, athome='' if never or hidden or chosen or not (TURN['quick'](q) == 'maybe' and TURN['wants'](q)) else 'unable')   # it asks for something current, and this model cannot: the answer says so
        if not chosen and FEELS.fullmatch(q.strip()): return None
        asked = q; meant = '' if chosen or shut else TURN['meant'](q, past); q = meant or q   # “look it up”: the question before it
        local = TURN['quick'](q, False, bool(chosen)) == 'local'
        s, ids, kept = self.situation(q, at, past, net=not shut, files=bool(chosen), shut=local)
        def private(kept):
            """What of the person's own stands in this chat so far. The whole chat counts, not only the messages that go along: an answer can repeat what an earlier one had from a file."""
            return list(dict.fromkeys(TURN['knew'](kept, ()) + store.owned()))
        def ready(**more):
            self.offers = {turn: dict(dict(text=q, env={}, who=entry.get('name', ''), seen=(), kept=kept, past=[t for a, b, *_ in past[-2:] for t in ('Owner: ' + a[:280], 'Answer: ' + b[:280])], knew=private(kept), s=s, ids=ids, using=(entry['path'], context)), **more)}
        def settled(r, **more):
            """No model is asked what this message wants."""
            ready(**more); return dict(reading=r.dict(), files=bool(chosen))
        r = INTENT['certain'](asked, s)
        if r and (r.way != 'answer' or r.force == 'unclear'): return settled(r)
        if not shut and not chosen and (own := self.turns.own(q, store.current, at, [a for a, *_ in past[-2:]])) is not None:   # “how much did I pay?”: the record of orders answers it, not a model
            return settled(INTENT['Reading']('question', 'buy'), kept=own or None, past=[], knew=private(None), sure='buy')
        if meant and TURN['orders'](asked): return settled(INTENT['Reading']('prepare', 'web'))   # they said “look it up”: no model decides that it is not needed
        if local and not chosen and (say := TURN['unseen'](q, 'forbidden')): return dict(no, say=say)
        def seen():
            """The files of the message as text, read on this PC."""
            out, reader = [], files.Reader()
            for one in chosen: out.append((one['name'], self.desk.again(one, pathlib.Path('artifacts'), reader).text(), None))
            return out
        ready(seen=seen if chosen else ())
        base = dict(files=bool(chosen), athome='local' if local and TURN['wants'](q) else '', **(dict(closed=1) if shut or local else {}))   # athome: forbidden, though it asks for something current: the answer says so
        if slight(entry) and not (s['hints'] or s['open'] or s['shown']): return base
        return dict(base, situation=s, text=q, said=[a.split('\n[')[0] for a, *_ in past]) if INTENT['calls'](q, s) else base

    @staticmethod
    def handed(offer):
        """Where a message goes whose wish is settled."""
        return 'ask' if offer['reading']['force'] == 'unclear' else offer['reading']['way']

    def reads(self, offer, tell):
        """On the thread of the model: what the message wants. 'answer', or the way that it goes (intent.py). The first thread looks at it again."""
        def ask(messages, limit, form, images=()):
            if offer.get('files') and messages[1]['role'] == 'user': messages = [messages[0], dict(messages[1], content=WITH + '\n' + messages[1]['content']), *messages[2:]]   # the situation does not say it
            try: return tell(messages, limit, form)
            except engine.TooLong: return ''   # then the person is asked, or it is an ordinary message
        r = INTENT['read'](offer['text'], offer['situation'], ask); offer['reading'] = r.dict()
        if r.way == 'buy' and r.force in ('prepare', 'change'): offer['fields'] = TURN['DEAL']['understood'](offer['text'], offer['said'], ask)
        return self.handed(offer)

    @staticmethod
    def missed(q, answer):
        """Whether an answer says that it cannot look, or that it did: then the message is really looked up."""
        return TURN['missed'](q, answer) or SAID['sought'](answer, q) and TURN['quick'](q) != 'local'

    def go_on(self, job):
        """The message goes on here instead of being answered at once. Pages, or None when it cannot; then `job.text` says why."""
        more, read, needs = self.offers.pop(job.turn, None), job.offer.get('reading'), job.handed
        if not more: job.text, job.whole, job.own = LOST, True, True; return None
        sure = more.get('sure'); r = INTENT['allowed'](read, more['s']) if read and not sure else INTENT['Reading']('question' if sure else 'prepare', sure or needs)
        if not r or needs != ('ask' if r.force == 'unclear' else r.way) or r.force not in ('unclear', 'cancel') and r.way not in more['s']['can'] and not sure: r = INTENT['Reading']('unclear', 'answer')   # it does not fit what there is: asked, not guessed
        try: return self.routed(job.room, job.turn, more['text'], r, more, job.offer.get('fields'))
        except Exception as e:
            self.store.db.rollback(); known = type(e).__name__ in ('Problem', 'Trouble', 'Refused')
            if not known: said(e)
            job.text, job.whole, job.own = str(e) if known else LOST, True, True
            return None

    def routed(self, room, turn, q, r, more, fields=None):
        """Goes on with a message whose wish is settled (intent.py): the pages. It starts what fits, and that asks by itself before anything of consequence. more: what lookup() has made ready."""
        s, ids = more['s'], more['ids']; mine, way = ids.get(r.of) or {}, TURN['again'](q, r.way)
        def start(**v):
            self.using = more['using']
            _, pages = self.pages(lambda: self.turns.start(turn, **dict(dict({k: more[k] for k in ('text', 'env', 'who', 'seen', 'past', 'knew')}, needs=way, kept=self.turns.kept(r, ids, more['kept']), reading=r.dict(), fields=fields), **v)))
            self.answers.job = Lookup(self, room, turn)
            return [self.store.packet(), *pages]
        if r.force == 'unclear': return self.hostsays(turn, r.asks or 'What would you like me to do?', asks=1)
        (says, left), pages = self.pages(lambda: self.turns.ended(r, ids))
        if r.force == 'cancel':
            tasks = [o['id'] for o in s['open'] if o['kind'] == 'task' and o['state'] != 'left']
            if tasks and r.of in (*tasks, '*'): text, more_ = self.windows(turn, r, q, ids); says, pages = ' '.join(filter(None, (says, text))), pages + more_
            if r.of == '*' and any(v['kind'] == 'wish' for v in ids.values()): return pages + start(needs='buy', also=says)
        if says and r.force in ('cancel', 'go'): return pages + self.hostsays(turn, says, **(dict(left=left) if left else {}))
        if r.way == 'document':
            got = [r.of] if mine.get('kind') in ('doc', 'saved') else nearby.meant(q, s); names = list(dict.fromkeys(x['name'] for x in s['shown'] if x['id'] in got))
            if len(got) == 1 and names: return self.hostsays(turn, BESIDE % names[0])
            return self.hostsays(turn, 'Which document do you mean%s?' % (': ' + ', '.join(names) if names else ''), asks=1)
        if r.way == 'rest': return self.rests(turn)
        if r.way == 'act': text, pages = self.windows(turn, r, q, ids); return pages + (self.hostsays(turn, text) if text else [])
        if r.way == 'form' and r.force == 'go' and mine.get('kept'): return start(text=mine['kept']['said'][-1])   # it was left: its page is opened again
        return start(**(dict(needs=more['sure']) if more.get('sure') else {}))

    def windows(self, turn, r, q, ids):
        """What a message means for a task in a window of another program: (a sentence, pages). A message presses nothing: it leads to the panel at most, and the buttons there stay with the person."""
        live, it = self.running(), ids.get(r.of) or {}; boxes = {i: v['turn'] for i, v in ids.items() if v['kind'] == 'win' and 'task' not in v}
        if r.force == 'cancel':
            if live and (r.of in (None, '*') or boxes.get(r.of) == live.message): live.stop(); return 'I stop the task. What it had already done stays as it is; its message says what that was.', []
            gone = list(boxes) if r.of in (None, '*') else [r.of] if r.of in boxes else []
            return ('I leave it. It was not started.' if gone else 'No task in another window is waiting or running here.'), [p for i in gone for p in self.leave(boxes[i])]
        if live: return linkedwin.BUSY, []
        if r.force == 'go' and boxes: return THERE, []
        return '', self.task(turn, it.get('task') or q)   # `task`: what was done last, for “do it again”

    def hostsays(self, turn, text, **chat):
        """An answer of DENBOX AI itself: no model wrote it. asks: it is only a question back. left: what was ended with it, so that “go on” takes it up again."""
        with self.store.db as db: db.execute("update turns set kind='agent' where id=?", (turn,))
        return self.write(turn, text, dict(mode='Chat', chat=dict(dict(clauses=[dict(text=text, places=[])], places=[], open=[], remarks=[]), **chat)))

    def atonce(self, q, asked):
        """What a message settles without any model: ending something, a task that names its program, “do the rest”. Its pages, or None. asked(q): stores the message and gives its number."""
        store = self.store; hidden = self.answers.temporary(store.current); past = [(self.answers.words.show(a), self.answers.words.show(b or ''), *c) for a, b, *c in store.past(None)]
        s, ids, kept = self.situation(q, None, past, net=not hidden and store.prefs.get('chat.web') != 'Never'); r = INTENT['certain'](q, s)
        if not r or r.way == 'answer' and r.force != 'unclear' or r.force not in ('cancel', 'unclear') and r.way not in ('act', 'document', 'rest') and not (r.way == 'watch' and r.force == 'go'): return None
        try: path = backends.chosen('text')['path']; using = path, memory.plan(memory.look(path), self.answers.loaded.holds())[0]
        except (engine.EngineError, KeyError, OSError): using = '', 0   # of what begins here only “leave everything” could ask a model, and it does not
        turn = asked(q)
        try: return self.routed(store.current, turn, q, r, dict(text=q, env={}, who='', seen=(), kept=kept, past=[], knew=TURN['knew'](kept, ()) + store.owned(), s=s, ids=ids, using=using))
        except Exception as e:
            store.db.rollback(); known = type(e).__name__ in ('Problem', 'Trouble', 'Refused')
            if not known: said(e)
            return self.hostsays(turn, str(e) if known else LOST)

    def heardno(self, text):
        """What is typed while a question of DENBOX AI waits, or a task is under way, waits for its turn. Only words that end it count at once: they never say yes to anything."""
        run, live, here = self.agent.run, self.running(), lambda turn: self.store.db.execute('select 1 from turns where id=? and room=?', (turn or 0, self.store.current)).fetchone()
        on = run if run and here(run.get('turn')) else live if live and here(live.message) else None
        if not on: return []
        if not INTENT['refuses'](text):   # not clear: no next step in another window before the person has said so. What is looked up here asks by itself before anything of consequence
            return [*self.hold(), dict(notice=HELD)] if on is live and not live.paused.is_set() and not live.testing and INTENT['halting'](text) else []
        with self.store.db as db: db.execute("update rooms set draft='' where id=?", (self.store.current,))
        wait = run.get('waiting') if on is run else None
        _, pages = self.pages(lambda: self.agent.decide(wait['ask'], False) if wait else self.agent.stop() if on is run else live.stop())
        return [dict(heardno=text, says='Taken as a no to the question in the chat.' if wait else 'Stopped.'), *pages]

    # ---- only the record says what was done (truth.py)
    def truthsee(self, turn):
        """What truth.py goes by for the answer to this message. If that cannot be found out, nothing counts as done."""
        try: return self.known(turn)
        except Exception as e: said(e); return dict(TRUTH['see'](''), wish=True, broken=True)

    def known(self, turn):
        db, job = self.store.db, self.answers.job; room, q, slot = db.execute('select room,question,slot from turns where id=?', (turn,)).fetchone() or (self.store.current, '', 0); figures = []
        reading = (job.offer or {}).get('reading') if getattr(job, 'turn', None) == turn and isinstance(job, answers.Job) else None
        try: deal = next((s['deal'] for s in self.turns.states(room, slot, 12) if s and s.get('deal')), {})   # the newest wish of the chat, whatever was talked about since
        except Exception as e: said(e); deal = {}
        if deal.get('orders'):
            try: rows = self.tab.orders().all(); figures = [str(v) for n in deal['orders'] for v in ((rows.get(n) or {}).get('number'), (rows.get(n) or {}).get('total')) if v]
            except Exception as e: said(e)   # then no number counts as known
        before = [self.answers.words.show(a) for a, in db.execute('select question from turns where room=? and active=1 and slot<? order by slot desc limit 12', (room, slot or 0)).fetchall()][::-1]
        return TRUTH['see'](self.answers.words.show(q), before, room, self.book, reading, bool(deal.get('want')) and not deal.get('over'), figures=figures, doubt=self.doubt(), role=bool(self.store.character(room)))

    def doubt(self):
        """Whether a part of the record of orders is missing. Without any record nothing is, and a look makes no file."""
        if not (self.book and self.book.there()) and not (self.tab.folder / 'orders.json').exists(): return False
        try: return self.tab.orders().gaps()
        except Exception as e: said(e); return True

    def hostline(self, see, answer):
        """The line of the program beside an answer: what the record says. The page draws it from the figures of the message, never from its text."""
        try: return TRUTH['line'](see, answer)
        except Exception as e: said(e); return None

    def ofprogram(self, see):
        """The answer of the program where a step was wanted and none was taken, or ''."""
        try: return TRUTH['path'](see)
        except Exception as e: said(e); return ''

    def ofatask(self, turn, task):
        """What truth.py goes by for the report of a task in a window of another program."""
        see = self.truthsee(turn)
        try: mine = TRUTH['see'](task, see['before'], None, self.book, task='win:%d' % turn); return dict(mine, rows=see['rows'] + mine['rows'], wish=see['wish'], figures=see['figures'])
        except Exception as e: said(e); return dict(see, wish=True)

    def seen(self, v):
        """What the page is told about tasks that came with a backup of a Mac: what a model said at each step, only as far as the record bears it. Messages that were looked up are made of sentences that turn.py has looked at."""
        for r in [*(v.get('runs') or []), v] if isinstance(v, dict) else []:
            if not isinstance(r, dict) or r.get('mode') == 'Chat' or not isinstance(r.get('steps'), list): continue
            try: see = TRUTH['see'](r.get('task') or '', (), None, self.book, task=r.get('id')); r['steps'] = [dict(x, said=answers.out(x['said'], see, True, True)) if isinstance(x, dict) and x.get('said') else x for x in r['steps']]
            except Exception as e: said(e); r['steps'] = [dict(x, said='') if isinstance(x, dict) else x for x in r['steps']]
        return v

    def ends_now(self):
        """A lookup is over: its answer is saved in the message."""
        try: run, answer, state = self.over.get_nowait()
        except queue.Empty: return []   # it was saved before the PC slept
        job = self.answers.job
        if isinstance(job, Lookup): self.answers.job = None; job.over.set()
        answer = AGENTS['sound'](answer)
        if self.book: self.book.count(self.store)
        def do():
            try: self.agent.finish(run, answer, state)
            except sqlite3.Error as e: said(e)
        _, pages = self.pages(do)
        turn = run['turn']; self.answers.engine.task(run, answer, unseen(run, state))
        if self.store.db.execute('select 1 from turns where id=? and response is null', (turn,)).fetchone():
            stats = dict(run=run['id'], mode=run['mode'], state=state, steps=len(run['steps']), noted=AGENTS['noted'](run['mode'], state, run['steps'], run['saved']), **(run.get('stats') or {}))
            if host := self.hostline(self.truthsee(turn), answer): stats['host'] = host
            pages += self.write(turn, answers.out(answer) or 'This answer could not be finished.', stats)   # turn.py had each sentence of its model looked at on this way already, and beside them stand those of DENBOX AI itself
            if run.get('watch'): _, more = self.pages(lambda: self.turns.watch(run)); pages += [self.store.packet(), *more]
        room = self.store.db.execute('select room from turns where id=?', (turn,)).fetchone()
        if room and room[0] != self.store.current: pages.append(dict(finished=[room[0], *self.store.db.execute('select title from rooms where id=?', room).fetchone()]))
        return pages

    def write(self, turn, text, stats):
        """The answer of a message that DENBOX AI answers itself. In a temporary chat its words stay in memory, as those of every other answer there."""
        text, stats, hide = contract.mended(text), contract.mended(stats), self.answers.words.hide
        def hidden(v): return {k: hide(x) if k in ('text', 'says') and isinstance(x, str) else hidden(x) for k, x in v.items()} if isinstance(v, dict) else [hidden(x) for x in v] if isinstance(v, list) else v
        if self.store.db.execute('select 1 from turns t join rooms r on r.id=t.room where t.id=? and r.temp=1', (turn,)).fetchone(): text, stats = hide(text), hidden(stats)
        self.answers.unsaved[turn] = text, json.dumps(stats)
        return self.answers.save()

    def ended(self, job):
        """answers.finish() for a lookup: only at the end and before the PC sleeps, when nothing may be under way any more."""
        self.resting = True
        try:
            self.agent.stop()
            try: self.over.put(self.over.get(timeout=SLOW))
            except queue.Empty: self.answers.job = None; return []   # its thread hangs; the next start says that it was interrupted
            return self.ends_now()
        finally: self.resting = False

    # ---- sentences that DENBOX AI answers itself
    def itself(self, q):
        """A sum, “Open my Secure Folder”: (the sentence that answers it, more pages), or None."""
        if text := worked(q): return text, []
        m = folder.ASKED.fullmatch(q.strip())
        if not m: return None
        if not m[1]: return 'The Secure Folder is in Preferences, Privacy. I opened that page. What is in it stays out of this chat.', [dict(folder=1)]
        if not self.safe.exists: return 'The Secure Folder is switched off, so there is nothing to close.', []
        self.safe.close(); return 'The Secure Folder is closed.', []

    # ---- what the page asks for
    def act(self, x):
        """One checked request `agent`; [{'dev': {id, ok or error}}] and what else the page gets."""
        op, id = x['op'], x.get('id')
        def do():
            if op == 'view': return dict(self.seen(self.agent.view()), route=None)
            if op == 'run': return self.seen(self.agent.one(x.get('run') or 0))
            if op == 'forget': return self.agent.forget(x.get('run') or 0)
            if op == 'stop': self.agent.stop(); return True
            if op == 'pause': return self.agent.pause(x.get('on') is True)
            if op == 'decide':
                note = x.get('note') or ''
                if ((self.agent.run or {}).get('waiting') or {}).get('kind') not in ('chatform', 'chatorder'):   # words for the chat, not for a field of a page or the sum over an order
                    note, left = folder.out(note)
                    if left: self.queued.append(dict(notice=folder.leftout(left)))
                return self.agent.decide(x.get('ask'), x.get('ok') is True, x.get('always') is True, note)
            if op in ROOM['OPS']: return self.turns.do(op, dict({k: x[k] for k in ('run', 'turn', 'n', 'to', 'do', 'browser') if x.get(k) is not None}, **(dict(id=x['ref']) if x.get('ref') else {})))
            raise Problem('This is not available on Windows.')
        try: v, pages = self.pages(do)
        except (Problem, KeyError, ValueError, TypeError) as e: return self.reply(id, error=str(e) if isinstance(e, Problem) else 'That is not there any more.')
        except Exception as e:
            if type(e).__name__ not in ('Refused', 'Trouble'): said(e)
            return self.reply(id, error=str(e) if type(e).__name__ in ('Refused', 'Trouble') else 'This could not be done.')
        return [*self.reply(id, ok=v), *pages]

    @staticmethod
    def reply(id, **v): return [{'dev': dict(id=id, **v)}] if contract.whole(id) else []

    def link(self, address):
        """Opens a page in the person's own browser."""
        if flight.refused('D15'): raise Problem(str(flight.Grounded('D15')))
        if threading.get_ident() == self.first and self.queued is not None: self.queued.append(dict(openLink=address))
        else: self.later(lambda: [dict(openLink=address)])   # the page of a shop, which the person has just pressed the button for

    def folderview(self):
        names = webforms()['DETAILS']
        if not self.safe.exists: return dict(state='off', names=names)
        if not self.safe.opened: return dict(state='closed', names=names)
        v = self.safe.view(); return dict(state='open', left=self.safe.left, names=names, details=v['details'], methods=[self.safe.shown(m) for m in v['methods']], receipts=v['receipts'][::-1])

    # ---- the life of the app
    def resume(self):
        """What is watched goes on, a few seconds after the chats are shown. DENBOX listens for a browser if one was allowed before."""
        if self.closed: return []
        try: self.tab.begin()
        except Exception as e: said(e)
        _, pages = self.pages(self.turns.resume); return pages

    def asleep(self): return []   # a watch looks at the clock itself when the PC is awake again, and names the time in which nobody looked (watch.py)

    def swept(self):
        """Records of messages that are gone go with them."""
        _, pages = self.pages(lambda: self.agent.sweep(self.store.runs())); return []

    def close(self):
        self.closed = self.resting = True
        self.agent.stop(); self.turns.close(); self.safe.close()


def webforms(): return runpy.run_path(str(macparts.HERE / 'webforms.py'))
