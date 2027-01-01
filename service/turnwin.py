"""Ordinary messages that need something current, on Windows (docs/CHAT_AGENT.md). upstream's Mac modules do the work (turnroom.py, turn.py, gate.py, watch.py, webforms.py); this gives them
what is different here: the one model of answers.py, the first thread of the service, the window for pages, and the keys of Windows.

One thing at a time: while a message is looked up, `Lookup` stands in answers.job, so no other answer begins, and Stop, sleep and the end reach it like an answer."""
import base64, json, os, pathlib, queue, re, runpy, sqlite3, sys, threading, traceback, types

import answers, backends, contract, engine, files, flight, folder, gamewin, gamewire, guard, macparts, memory, offline, orders, places, routes, vault

# macparts changes how these are loaded
AGENTS, ROOM, BROWSE, PUBLIC, SAID, GAMES = (runpy.run_path(str(macparts.HERE / n)) for n in ('agent.py', 'turnroom.py', 'browse.py', 'publicweb.py', 'said.py', 'gameroom.py'))
TURN, GATE, WORK = ROOM['TURN'], ROOM['WORK']['GATE'], ROOM['WORK']
SLOW = 8        # seconds that a stopped lookup may take to end before the PC sleeps or the app closes
PLAYED = 'DENBOX AI closed while it was working in a game. It lets go of every key when that happens. I do not know how far the game got or whether it saved, so look at it first. Nothing goes on by itself.'
NEEDS_OWN = 'For a game I need a model that runs in DENBOX AI itself, because pictures and words of the game stay on this PC. Choose a model file in Preferences, Model.'
LOST = 'This could not be looked up. Send the message again.'


FEELS = re.compile(r"(?is)(?:i['’ ]?a?m|i feel|i['’]?ve been)\b(?!.*(?:\?|\b(?:look|find|check|search|get|show|tell|need|want|give|how|what|when|where|which|who|weather|price)\b)).{0,200}")   # “I am so sad today” asks for nothing: no question to the model first, which takes long on a PC without a graphics card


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
    def __init__(self, store, later, answers_, desk, web=None, window=None, line=None, keys=None, show=None, play=None, player=None, wire=None, names=None):
        """play: the way to a game window (gamewin.Door). The others after desk are for tests. show: draws a page of the browser window for the person."""
        self.store, self.later, self.answers, self.desk = store, later, answers_, desk
        self.closed, self.first, self.resting, self.offers, self.queued, self.over = False, threading.get_ident(), False, {}, None, queue.SimpleQueue()
        AGENTS['Agent'].start.__globals__['traceback'] = ROOM['Turns'].start.__globals__['traceback'] = QUIET
        TURN['LATER']['Watches'].start.__globals__['traceback'] = QUIET
        self.agent = AGENTS['Agent'](store.db, types.SimpleNamespace(root=None, unsaved=0), self.emit, Problem, onmain=self.onmain, far={}, gate=GATE['Gate'], journal=GATE['Journal']())
        self.keys, self.task = keys, lambda turn, text: None   # `task`: opens the panel for a window of another program in this message
        self.safe = Folder(pathlib.Path('secure').resolve(), self, lambda reason: True) if keys is None else folder.Folder(pathlib.Path('secure').resolve(), keys, lambda reason: True)   # no question who is there: Windows has asked that when the person signed in, and the page says so
        web, window = web or (lambda: PUBLIC['Web']()), window or (lambda: BROWSE['Window'](lambda e: None, quiet=True))
        self.turns = ROOM['Turns'](self.agent, AGENTS, web, window, BROWSE, lambda: store.prefs, store.setting, self.link, model=self.mind, grounded=lambda: bool(flight.refused('D4')), folder=self.safe, **(dict(line=line) if line else {}))
        names = names or gamewin.Names(play or gamewin.Door(), lambda: bool(self.games.live))
        self.games = GAMES['Games'](self.agent, self.turns, GATE, vars(gamewire), wire or (lambda told: gamewin.wire(play, told) if play else None), names, player=player, playing=names.playing)   # a message about a game: one yes, one running line. It joins `turns` by itself
        GAMES['Games'].start.__globals__['traceback'] = QUIET
        for run, turn in store.runs().items():   # what was under way when the app ended is told in its message
            row = store.db.execute("select id from turns where id=? and (response is null or response like 'Interrupted.%')", (turn,)).fetchone()
            if row and (one := self.agent.one(run)): self.write(row[0], PLAYED if self.agent.journal.played(run) else one['answer'] or 'DENBOX AI closed before this message was answered.', dict(run=run, mode=one['mode'], state='interrupted', steps=len(one['steps']), noted=AGENTS['noted'](one['mode'], 'interrupted', one['steps'], [])))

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
        if threading.get_ident() == self.first and self.queued is not None: return self.queued.append(page)
        self.later(lambda: [self.shown(page)])

    def shown(self, page):
        """Of a message in another chat the page gets only that something is going on."""
        return page

    def pages(self, do):
        """Runs `do` on the first thread, and returns what was emitted meanwhile, in its order."""
        was, self.queued = self.queued, []
        try: v = do(); return v, self.queued
        finally: self.queued = was

    # ---- the way of a message
    def mind(self, stop, tell, born): return Mind(self.answers, *self.using, stop)

    def lookup(self, q, turn, slot, entry, context, chosen, past, plain):
        """Whether the model is asked what this message needs before it answers: what run() in answers.py goes by, or None. Most messages are plain, and nothing changes for them."""
        if plain: return None
        store = self.store
        never, hidden = store.prefs.get('chat.web') == 'Never', self.answers.temporary(store.current)
        if never or hidden or 'path' not in entry: return dict(kinds=[], closed=1, say='' if chosen else TURN['unseen'](q, 'never' if never else 'hidden' if hidden else 'unable'))
        if not chosen and FEELS.fullmatch(q.strip()): return None
        meant = '' if chosen else TURN['meant'](q, past); q = meant or q   # “look it up”: the question before it
        run, kept = self.turns.before(store.current, slot); how = TURN['quick'](q, bool(kept), bool(chosen))
        does = not chosen and bool(orders.meant(q))   # it may be meant for a program: the model says which
        if does and how == 'plain': how = 'maybe'
        if how == 'local':
            if not chosen and (say := TURN['unseen'](q, 'forbidden')): return dict(kinds=[], closed=1, say=say)
            return dict(kinds=[], closed=1, athome=1) if TURN['wants'](q) else None
        def seen():
            """The files of the message as text, read on this PC."""
            out, reader = [], files.Reader()
            for r in chosen: out.append((r['name'], self.desk.again(r, pathlib.Path('artifacts'), reader).text(), None))
            return out
        talked = [t for a, b, _ in past[-2:] for t in ('Owner: ' + a[:280], 'Answer: ' + str(b or '')[:280])]
        # `knew`: what of the person's own stands in this chat so far. The whole chat counts, not only the messages that go along: an answer can repeat what an earlier one had from a file.
        self.offers = {turn: dict(text=q, env={}, who=entry.get('name', ''), seen=seen if chosen else (), kept=kept, past=talked, knew=list(dict.fromkeys(TURN['knew'](kept, ()) + store.owned())), using=(entry['path'], context))}
        kinds = [] if how != 'maybe' else [k for k in TURN['offered'](q, bool(kept), bool(chosen), store.prefs.get('comporder') != 'Off') if k != 'window']
        if does and kinds and 'act' not in kinds: kinds.append('act')
        return dict(kinds=kinds, earlier=self.turns.brief(kept) if kept and kinds else '', meant=meant, text=q, talk=talked, files=bool(chosen))

    @staticmethod
    def needs(offer, tell):
        """On the thread of the model: 'answer', or what this message needs."""
        ask = lambda messages, limit, form, images=(): tell(messages, limit, form)
        return TURN['needs'](offer['text'] + ('\n[Files are attached to this message.]' if offer['files'] else ''), ask, offer['earlier'], kinds={k: v for k, v in TURN['KINDS'].items() if k in offer['kinds']}, talk=offer['talk'])

    missed = staticmethod(TURN['missed'])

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

    # ---- a message about a game
    def wish(self, q):
        """What this message wants of a game, if DENBOX has to do something for it (gameroom.py), or None: every other message, also one that asks something about a game."""
        return None if self.store.prefs.get('comporder') == 'Off' or self.answers.temporary(self.store.current) else self.games.wish(q, self.store.current)

    def model(self, pick):
        """The model of the open chat: ((its file, the size of the conversation), its name, ''), or why there is none."""
        a, no = self.answers, lambda why: (None, '', why)
        v = a.models(); way = routes.decide(self.store.db, self.store.current, v, pick)
        if way['why']: return no(way['why'])
        try: entry = backends.chosen('text') if way['key'] == (v['active'] or {}).get('key', '') else a.record(way['key'])
        except backends.EngineError as e: return no(str(e))
        if 'path' not in entry: return no(NEEDS_OWN)
        context, said = memory.plan(memory.look(entry['path']), a.loaded.holds())
        if a.loaded.ready(entry['path']) and a.loaded.context > context: context = a.loaded.context   # it is there already
        return ((entry['path'], context), way['name'], '') if context else no(said)

    def plays(self, turn, wish, pick=None):
        """The message `turn` goes on as one about a game. What cannot be is said there at once; else a card asks, and nothing is pressed before its yes. Pages."""
        says = self.games.facts(wish)
        if not says:
            self.using, name, says = self.model(pick)
            if not says:
                try: _, pages = self.pages(lambda: self.games.start(turn, wish, {}, name))
                except Problem as e: self.store.db.rollback(); says = str(e)
                else:
                    self.answers.job = Lookup(self, self.store.current, turn)
                    return [self.store.packet(), *pages]
        return self.write(turn, says, self.games.unbegun(wish, says))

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
        if text := self.turns.ends(q): return text, []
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
                if ((self.agent.run or {}).get('waiting') or {}).get('kind') != 'chatform':   # words for the chat, not for a field of a page
                    note, left = folder.out(note)
                    if left: self.queued.append(dict(notice=folder.leftout(left)))
                return self.agent.decide(x.get('ask'), x.get('ok') is True, x.get('always') is True, note)
            if op in ROOM['OPS']: return self.turns.do(op, dict({k: x[k] for k in ('run', 'turn', 'n', 'to', 'text') if x.get(k) is not None}, **(dict(id=x['ref']) if x.get('ref') else {})))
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
        self.queued.append(dict(openLink=address))

    def folderview(self):
        names = webforms()['DETAILS']
        if not self.safe.exists: return dict(state='off', names=names)
        if not self.safe.opened: return dict(state='closed', names=names)
        v = self.safe.view(); return dict(state='open', names=names, details=v['details'], methods=[self.safe.shown(m) for m in v['methods']], receipts=v['receipts'][::-1])

    # ---- the life of the app
    def resume(self):
        """What is watched goes on, a few seconds after the chats are shown."""
        if self.closed: return []
        _, pages = self.pages(self.turns.resume); return pages

    def asleep(self): return []   # a watch looks at the clock itself when the PC is awake again, and names the time in which nobody looked (watch.py)

    def swept(self):
        """Records of messages that are gone go with them."""
        _, pages = self.pages(lambda: self.agent.sweep(self.store.runs())); return []

    def close(self):
        self.closed = self.resting = True
        self.agent.stop(); self.turns.close(); self.safe.close()


def webforms(): return runpy.run_path(str(macparts.HERE / 'webforms.py'))
