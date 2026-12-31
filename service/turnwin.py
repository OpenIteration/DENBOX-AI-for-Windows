"""Ordinary messages that need something current, on Windows (docs/CHAT_AGENT.md). upstream's Mac modules do the work (turnroom.py, turn.py, gate.py, watch.py, webforms.py); this gives them
what is different here: the one model of answers.py, the first thread of the service, the window for pages, and the keys of Windows.

One thing at a time: while a message is looked up, `Lookup` stands in answers.job, so no other answer begins, and Stop, sleep and the end reach it like an answer."""
import base64, json, os, pathlib, queue, re, runpy, sqlite3, sys, threading, traceback, types, urllib.parse

import answers, contract, engine, files, flight, folder, guard, macparts, memory, offline, orders, places, tabwin, vault

# macparts changes how these are loaded
AGENTS, ROOM, BROWSE, PUBLIC, SAID, SEARCH, PAGE, ROBOTS = (runpy.run_path(str(macparts.HERE / n)) for n in ('agent.py', 'turnroom.py', 'browse.py', 'publicweb.py', 'said.py', 'searchers.py', 'searchpage.py', 'robots.py'))
TURN, GATE, WORK = ROOM['TURN'], ROOM['WORK']['GATE'], ROOM['WORK']
SLOW = 8        # seconds that a stopped lookup may take to end before the PC sleeps or the app closes
LOST = 'This could not be looked up. Send the message again.'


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
                if new or again or isinstance(e, places.Refused): return GATE['Refused'](str(e))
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
    def __init__(self, store, later, answers_, desk, web=None, window=None, line=None, keys=None, show=None, tab=None, robots=None):
        """The last seven are for tests. show: draws a page of the browser window for the person. tab: more for the shared tab of tabwin.py. robots: who knows the rules of a site for programs."""
        self.store, self.later, self.answers, self.desk = store, later, answers_, desk
        self.closed, self.first, self.resting, self.offers, self.queued, self.over = False, threading.get_ident(), False, {}, None, queue.SimpleQueue()
        AGENTS['Agent'].start.__globals__['traceback'] = ROOM['Turns'].start.__globals__['traceback'] = QUIET
        TURN['LATER']['Watches'].start.__globals__['traceback'] = tabwin.DESK['Desk'].changed.__globals__['traceback'] = QUIET
        self.agent = AGENTS['Agent'](store.db, types.SimpleNamespace(root=None, unsaved=0), self.emit, Problem, onmain=self.onmain, far={}, gate=GATE['Gate'], journal=GATE['Journal']())
        self.keys, self.task = keys, lambda turn, text: None   # `task`: opens the panel for a window of another program in this message
        def shut(): self.closed or self.emit(dict(agent=dict(folder='closed')))   # the page stops showing what was in it
        self.safe = Folder(pathlib.Path('secure').resolve(), self, lambda reason: True, told=shut) if keys is None else folder.Folder(pathlib.Path('secure').resolve(), keys, lambda reason: True, told=shut)   # no question who is there: Windows has asked that when the person signed in, and the page says so
        self.tab = tabwin.Desk(told=lambda v: self.emit(dict(agent=dict(tab=v))), grounded=lambda: bool(flight.refused('D4')), reveal=lambda p: self.queued.append(dict(tabFolder=1)), **(tab or {}))   # one tab of the person's own browser; nothing of it is there before a browser was allowed
        robots = robots or ROBOTS['Robots']()
        web, window = web or (lambda: PUBLIC['Web'](SEARCH['chosen']({}, standard=PUBLIC['SERVICES'], page=PAGE['service'](robots)))), window or (lambda: BROWSE['Window'](self.pressed, quiet=True))
        self.turns = ROOM['Turns'](self.agent, AGENTS, web, window, BROWSE, lambda: store.prefs, store.setting, self.link, model=self.mind, grounded=lambda: bool(flight.refused('D4')), folder=self.safe, desk=self.tab, robots=robots, **(dict(line=line) if line else {}))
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

    def shown(self, page):
        """The pages for it. Something that was waited for has happened: the message shows it, and a line says it in any chat. The host calls from the taskbar if another program is in front (MainWindow.Heard)."""
        news = (page.get('agent') or {}).get('news')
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

    def lookup(self, q, turn, slot, entry, context, chosen, plain):
        """Whether the model is asked what this message needs before it answers: what run() in answers.py goes by, or None. Most messages are plain, and nothing changes for them."""
        if plain: return None
        if not chosen and (say := worked(q)): return dict(kinds=[], closed=1, say=say)   # also when the message is answered again
        store = self.store
        at = (store.db.execute('select slot from turns where id=?', (turn,)).fetchone() or (slot,))[0]   # this message is stored already, and is none of the answers before it
        past = store.past(at)
        never, hidden = store.prefs.get('chat.web') == 'Never', self.answers.temporary(store.current)
        if never or hidden or 'path' not in entry:
            say = '' if chosen else TURN['unseen'](q, 'never' if never else 'hidden' if hidden else 'unable') or (TURN['outside'](q, [self.answers.words.show(a) for a, *_ in past]) if hidden else '')
            unable = not (never or hidden or chosen or say) and TURN['quick'](q) == 'maybe' and TURN['wants'](q)   # it asks for something current, and this model cannot: the answer says so
            return dict(kinds=[], closed=1, say=say, athome='unable' if unable else '')
        if not chosen and FEELS.fullmatch(q.strip()): return None
        asked = q; meant = '' if chosen else TURN['meant'](q, past); q = meant or q   # “look it up”: the question before it
        def private(kept):
            """What of the person's own stands in this chat so far. The whole chat counts, not only the messages that go along: an answer can repeat what an earlier one had from a file."""
            return list(dict.fromkeys(TURN['knew'](kept, ()) + store.owned()))
        offer = dict(text=q, env={}, who=entry.get('name', ''), seen=(), past=[], using=(entry['path'], context))
        if not chosen and (own := self.turns.own(q, store.current, at, [a for a, *_ in past[-2:]])) is not None:   # “how much did I pay?”: the record of orders answers it, not a model
            self.offers = {turn: dict(offer, kept=own or None, knew=private(None))}
            return dict(kinds=['buy'], earlier='', meant='', text=q, talk=[], files=False)
        run, kept = self.turns.before(store.current, slot); how = TURN['quick'](q, bool(kept), bool(chosen))
        does = not chosen and bool(orders.meant(q))   # it may be meant for a program: the model says which
        if does and how == 'plain': how = 'maybe'
        if how == 'local':
            if not chosen and (say := TURN['unseen'](q, 'forbidden')): return dict(kinds=[], closed=1, say=say)
            mine = dict(text=q, kept=kept) if ((kept or {}).get('deal') or {}).get('orders') else {}   # finish() in answers.py looks at what the answer says of an order
            return dict(kinds=[], closed=1, athome='local' if TURN['wants'](q) else '', **mine) if mine or TURN['wants'](q) else None
        def seen():
            """The files of the message as text, read on this PC."""
            out, reader = [], files.Reader()
            for r in chosen: out.append((r['name'], self.desk.again(r, pathlib.Path('artifacts'), reader).text(), None))
            return out
        talked = [t for a, b, _ in past[-2:] for t in ('Owner: ' + a[:280], 'Answer: ' + str(b or '')[:280])]
        self.offers = {turn: dict(offer, seen=seen if chosen else (), kept=kept, past=talked, knew=private(kept))}
        kinds = [] if how != 'maybe' else [k for k in TURN['offered'](q, bool(kept), bool(chosen), store.prefs.get('comporder') != 'Off', kept) if k != 'window']
        if kept and elsewhere(q, kept): kinds = [k for k in kinds if k not in ('earlier', 'further')]
        if does and kinds and 'act' not in kinds: kinds.append('act')
        return dict(kinds=kinds, earlier=self.turns.brief(kept) if kept and kinds else '', meant=meant, text=q, talk=talked, files=bool(chosen), order=bool(meant and TURN['orders'](asked)))

    @staticmethod
    def needs(offer, tell):
        """On the thread of the model: 'answer', or what this message needs."""
        ask = lambda messages, limit, form, images=(): tell(messages, limit, form)
        v = TURN['needs'](offer['text'] + ('\n[Files are attached to this message.]' if offer['files'] else ''), ask, offer['earlier'], kinds={k: v for k, v in TURN['KINDS'].items() if k in offer['kinds']}, talk=offer['talk'])
        return 'web' if v == 'answer' and offer.get('order') else v   # they said “look it up”: no model decides that it is not needed

    @staticmethod
    def missed(q, answer):
        """Whether an answer says that it cannot look, or that it did: then the message is really looked up."""
        return TURN['missed'](q, answer) or SAID['sought'](answer, q) and TURN['quick'](q) != 'local'

    unclaimed = staticmethod(TURN['unclaimed'])   # only the record says what became of an order

    def go_on(self, job, needs):
        """The message goes on here instead of being answered at once. Pages, or None when it cannot; then `job.text` says why."""
        more = self.offers.pop(job.turn, None)
        if not more: job.text, job.whole, job.own = LOST, True, True; return None
        if needs == 'act': return self.task(job.turn, more['text'])
        try:
            self.using = more.pop('using')
            _, pages = self.pages(lambda: self.turns.start(job.turn, needs=needs, **more))
        except Exception as e:
            self.store.db.rollback()
            if type(e).__name__ not in ('Problem', 'Trouble', 'Refused'): said(e)
            job.text, job.whole, job.own = (str(e) if type(e).__name__ in ('Problem', 'Trouble', 'Refused') else LOST), True, True
            return None
        self.answers.job = Lookup(self, job.room, job.turn)
        return [self.store.packet(), *pages]

    def ends_now(self):
        """A lookup is over: its answer is saved in the message."""
        try: run, answer, state = self.over.get_nowait()
        except queue.Empty: return []   # it was saved before the PC slept
        job = self.answers.job
        if isinstance(job, Lookup): self.answers.job = None; job.over.set()
        answer = AGENTS['sound'](answer)
        def do():
            try: self.agent.finish(run, answer, state)
            except sqlite3.Error as e: said(e)
        _, pages = self.pages(do)
        turn = run['turn']
        if self.store.db.execute('select 1 from turns where id=? and response is null', (turn,)).fetchone():
            stats = dict(run=run['id'], mode=run['mode'], state=state, steps=len(run['steps']), noted=AGENTS['noted'](run['mode'], state, run['steps'], run['saved']), **(run.get('stats') or {}))
            pages += self.write(turn, answer or 'This answer could not be finished.', stats)
            if run.get('watch'): _, more = self.pages(lambda: self.turns.watch(run)); pages += [self.store.packet(), *more]
        room = self.store.db.execute('select room from turns where id=?', (turn,)).fetchone()
        if room and room[0] != self.store.current: pages.append(dict(finished=[room[0], *self.store.db.execute('select title from rooms where id=?', room).fetchone()]))
        return pages

    def write(self, turn, text, stats):
        """The answer of a message that DENBOX AI answers itself. In a temporary chat its words stay in memory, as those of every other answer there."""
        text, stats, hide = contract.mended(text), contract.mended(stats), self.answers.words.hide
        def hidden(v): return {k: hide(x) if k == 'text' and isinstance(x, str) else hidden(x) for k, x in v.items()} if isinstance(v, dict) else [hidden(x) for x in v] if isinstance(v, list) else v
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
        """“Stop watching”, “Open my Secure Folder”: (the sentence that answers it, more pages), or None."""
        if text := self.turns.ends(q) or worked(q): return text, []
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
            if op == 'view': return dict(self.agent.view(), route=None)
            if op == 'run': return self.agent.one(x.get('run') or 0)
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
