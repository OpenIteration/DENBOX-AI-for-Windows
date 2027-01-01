"""The built-in engine joined to the Windows service: what happens (events.py), what may be repaired (mend.py), what the person corrects (enginelearn.py), and its page (enginepage.py). These files, and
enginehost.py, which joins them on the Mac, are the same as there. Here is only what is different: the names under which enginehost.py asks for a part of the app (App), what the page is told and asked, and
repairs that go the ways of this service. What Windows does not have is None below, so mend.py does not offer it. docs/ENGINES.md has the list.

Everything but the looks of a repair runs on the first thread of the service. Nothing here runs all the time: a timer lives only while an answer is written, while an event is open, or while a model is loaded."""
import collections, contextlib, hashlib, json, os, queue, re, shutil, sqlite3, sys, threading, time, types

import backends, builtin, cloud, contract, effects, engine as llama, flight, folder, guard, hardware, macparts, memory, places, routes, servers, turnwin, windows

H, L = macparts.load('enginehost.py'), macparts.load('enginelearn.py')
page, real = types.SimpleNamespace(**macparts.load('enginepage.py')), macparts.its(H, 'enginehost.py')
OFTEN, WATCH = 20, 2     # seconds between two looks at the PC, and only when something happens; between two looks at an answer that is being written
FEW, SOON = 3, 600       # after so many failures of the model in so many seconds nothing is asked again by itself
SHOWN = 'not_shown'      # the rule for a saved answer that the page does not show. replywin.py carries it out for every answer that it knows; its switch counts as before
LINE = ('cut', 'nothing_came', 'no_room')   # rules whose sentence the line of replywin.py says already, with its buttons
PAUSE, BUSY = 4, 20      # seconds between two pages that are looked up when nobody waits for them, and before the other try at a site that was too busy
TRY = 60                 # seconds for the test of a model that was loaded anew
SHALL = re.compile(r' Shall (?:it|I) [^?]*\?(?: Each step is asked about again\.)?')   # goes when there is no button for it here
WATCHED = frozenset('''no_sign not_shown wrong_chat unsaved unsaved_damaged typed_unsaved endless_thinking cut nothing_came nothing_by_hand no_room cut_by_hand at_the_limit odd_end odd_letters
    letters_by_hand left_open same_answer page_refused approval_waits inner_damaged inner_fails engine_down memory_short memory_critical disk_full slow errors database_locked asked_often'''.split())   # the rules whose event has a place in this app; tests/test_engineplaces.py makes each begin there. A model that is quiet is looked after by replywin.py alone, so silent_note, long_reading, stuck and stuck_away are not here
HELLO = [dict(role='user', content='Say hello in one short sentence.')]


class Problem(ValueError):
    """The text is for the person."""


def noted(e):
    """For the log: kind and place, never a text."""
    at = e.__traceback__
    while at and at.tb_next: at = at.tb_next
    print(f'engine: {type(e).__name__}' + (f' at {os.path.basename(at.tb_frame.f_code.co_filename)}:{at.tb_lineno}' if at else ''), file=sys.stderr, flush=True)


for names, file in ((H, 'enginehost.py'), (L, 'enginelearn.py')): macparts.its(names, file)['traceback'] = types.SimpleNamespace(print_exc=lambda *a, **k: noted(sys.exc_info()[1]))


def calm(pages):
    """pages.py for a question that nobody sits beside: one page after the other, with a pause, and one other try after a longer one where a site says that it is too busy. Several pages of one site at the same moment are what makes it say so."""
    class One(pages['Pages']):
        def __init__(self, *a, **k): super().__init__(*a, **k); self.alone, self.since = threading.Lock(), 0
        def search(self, text):
            try: return super().search(text)
            finally: self.since = time.monotonic()
        def read(self, *a, **k):
            with self.alone:
                for pause in (PAUSE, BUSY):
                    self.stop.wait(max(0, self.since + pause - time.monotonic()))
                    try: return super().read(*a, **k)
                    except pages['Refused'] as e:
                        if pause == BUSY or not getattr(e, 'busy', False) or self.stop.is_set(): raise
                    finally: self.since = time.monotonic()
    return dict(pages, Pages=One)


class Closed(Exception):
    """The app closes, and nothing more is done on its first thread."""


class Breaker:
    """As in health.py of the Mac app: after some failures of the model nothing is asked again by itself, until one answer succeeds."""
    limit = FEW
    def __init__(self): self.fails, self.state = [], 'HEALTHY'
    def failed(self):
        now = time.monotonic(); self.fails = [f for f in self.fails if f > now - SOON] + [now]
        if len(self.fails) >= FEW: self.state = 'DEGRADED'
        return self.state
    def worked(self): self.state = {'DEGRADED': 'RECOVERED', 'RECOVERY ATTEMPT': 'RECOVERED'}.get(self.state, 'HEALTHY'); self.fails = []


class Pulse(H['Pulse']):
    """Processor time of the model, as Windows counts it for its Job Object. It has no graphics card here, and what it reads from the disk is not counted."""
    def __init__(self): pass
    def read(self, model):
        s = getattr(model, 'spent', lambda: None)(); return (None, None, None) if s is None else (s, 0.0, 0)


class Stopped:
    """The answers that the person stopped. One that a repair ended is none of them."""
    def __contains__(self, job): return bool(job.stopped and not getattr(job, 'ours', False))


class App:
    """The names that enginehost.py asks studio.py for on the Mac, and what they are here. Each is looked up when it is asked, so nothing is kept twice."""
    def __init__(self, side):
        s, self.side, self.put = side.s, side, {}; none = lambda *a, **k: None; go = types.SimpleNamespace
        def cleared(): s.answers.loaded.drop()
        self.live = dict(db=lambda: s.store.db, store=lambda: s.store, job=lambda: s.answers.job, unsaved=lambda: s.answers.unsaved, agent=lambda: s.chat.agent, measuring=lambda: s.fetch.testing, warm=lambda: side.warm if s.answers.loaded.held else None,
                         learn=lambda: side.learn, set_aside=lambda: s.set_aside)
        self.fixed = dict(VERSION=windows.VERSION, stopped=Stopped(), stayed=side.away, talk=None, AppHelper=go(callAfter=side.after, callLater=side.later), quitting=side.over, breaker=Breaker(), drawings=side.drawings, onmain=side.onmain, inview=side.inview, history=side.again, send=side.emit,
                          flights=go(refused=flight.refused), health=go(events=lambda n: [], record=none, bundle=lambda: []), browse=turnwin.BROWSE, link=go(mb=none), thismac=dict(clone=os.link), dev=go(unsaved=0), typed={}, powermode=lambda: ('',), costly=lambda: hardware.known(hardware.metered),
                          background=None, delegate=go(act=lambda x: side.emits(lambda: s.question(x))), boot=dict(safe=False, abnormal=False), halfbackup=False, keepanswers=lambda again=True: side.emits(lambda: s.answers.save(first=False)), putanswer=side.write, quell=side.quell, cool=cleared, restarted=cleared,
                          routes=routes, know=go(connect=lambda: go(close=none), search=side.search), perf=go(sense=side.sense), hub=go(active=side.active, registry=dict, installed=dict, trouble=lambda: '', UNKNOWN='?', ENGINE=dict(own=lambda runtime: runtime == 'llama', need=side.need)), view=go(evaluateJavaScript_completionHandler_=side.ask))

    def __getitem__(self, k): return self.put[k] if k in self.put else self.live[k]() if k in self.live else self.fixed[k]
    def __setitem__(self, k, v): self.put[k] = v
    def get(self, k, other=None):
        try: return self[k]
        except KeyError: return other


class Side:
    """One for the open data folder. `left`: what was open when the app ended, read before the history was opened."""
    def __init__(self, service, left):
        self.s, self.first, self.over, self.away, self.warm = service, threading.get_ident(), threading.Event(), collections.deque(maxlen=200), types.SimpleNamespace(poll=lambda: None)
        self.on, self.looks, self.number, self.times, self.shown, self.path, self.ticking = True, {}, 0, 0, False, None, False
        self.drawings, self.page, self.learn = page.Drawn(), types.SimpleNamespace(), None; self.app = App(self)
        self.care = Care(self, left) if (macparts.HERE / 'triggers.json').is_file() else H['Off']('The list of its rules is not in this copy of DENBOX AI.')
        s, store = service, service.store
        self.learn = L['Learn']('experience', types.SimpleNamespace(db=lambda: store.db, remembers=self.remembers, names=self.names, stays=self.stays, doors=self.door, save=self.save, away=self.elsewhere, services=self.services), self.told, self.onmain, keys=self.key)
        self.learn._main = self.onmain   # the first thread of the service is not always the first one of the program
        remove = store.remove_turns
        def removed(turns): remove(turns); self.s.keeper.gone(turns); self.over.is_set() or self.learn.lost(turns)   # what was remembered from a message goes with it. While the app closes only temporary chats go, and of them nothing is remembered
        def gone(rooms): effects.forget(service.ledger, rooms); self.learn.gone(rooms)
        store.gone, store.remove_turns = gone, removed; self.page.drawn = self.drawn; self.care.page(self.page, page.Wrong); self.learn.page(self.page, Problem)
        self.learn.gone([r for r, in store.db.execute('select id from rooms')], only=True)

    # ---- threads
    def after(self, f, *a):
        """Does something on the first thread, soon. A mistake in it costs nothing but itself."""
        def go():
            if not self.over.is_set():
                try: f(*a)
                except Exception as e: noted(e)
            return []
        if self.s.later: self.s.later(go)

    def later(self, seconds, f, *a): t = threading.Timer(seconds, self.after, (f, *a)); t.daemon = True; t.start()

    def onmain(self, f):
        if threading.get_ident() == self.first: return f()
        done = queue.SimpleQueue()
        def run():
            try: done.put((f(), None))
            except Exception as e: done.put((None, e))
            return []
        if self.s.later: self.s.later(run)
        while True:
            try: v, e = done.get(timeout=.1)
            except queue.Empty:
                if self.over.is_set(): raise Closed from None
                continue
            if e: raise e
            return v

    # ---- to the page
    def emits(self, do):
        """What `do` returns goes to the page, in its place among everything else."""
        if self.s.later: self.s.later(lambda: [] if self.over.is_set() else do())
    def emit(self, page_): self.emits(lambda: [page_])
    def again(self, turn=None): self.emits(lambda: [self.s.keeper.packet(turn) | (dict(again=1) if turn else {})])

    def noticed(self, p):
        """Every packet comes by here on its way."""
        if self.over.is_set(): return p
        if 'rows' in p:
            p['awaits'] = self.drawings.asks()
            for r in p['rows']:
                if (v := self.drawings.open.get(r[0])) and r[2] is not None: v['cut'] = len(r[2])   # door.py gives the page only the beginning of a very long answer
            self.s.keeper.look(); p['line'] = self.s.keeper.said(p['current'])   # the line of a chat comes with it
            self.tick()
        else: self.care.sent(p)
        return p

    def told(self, v):
        """From enginelearn.py, on any thread."""
        def go():
            out = [dict(learn=v)] if 'kept' in v or 'said' in v else []
            return out + [dict(engine=page.told(dict(changed=True) if out else v))]
        self.emits(go)

    # ---- what the page says of itself
    def ask(self, code, back):
        """enginehost.py asks its page with a line of JavaScript. Here the page (host/adapter.js) knows the question, and only the number of the message goes there."""
        turn = re.search(r"getElementById\('t(\d+)'\)", code)
        if not turn: return
        self.number += 1; self.looks[self.number] = back; self.looks.pop(self.number - 20, None); self.emit(dict(pageLook=dict(ask=self.number, turn=int(turn[1]))))

    def seen(self, x):
        self.on = bool(x['on'])
        if x.get('refused'): self.refused(x.get('room'))
        if back := self.looks.pop(x.get('ask'), None): back(json.dumps(dict(page=True, room=x.get('room'), there=x.get('there') is True, done=x.get('done') is True, chars=max(0, x.get('chars') or 0))), None)
        self.s.keeper.look(); self.tick(); return []

    def refused(self, room):
        """The page could not draw a chat."""
        rows = self.s.store.rows(); last = next((r[0] for r in reversed(rows) if r[2] is not None), None); back = self.care.sent(dict(rows=[(last, '')], current=room)) if last else None
        self.drawings.done.pop(last, None)   # it stood there once, and does not now
        if back: back(None, types.SimpleNamespace(code=lambda: 4))

    def inview(self, turns):
        turns, store = list(turns), self.s.store
        if not self.on or self.s.gone: return dict.fromkeys(turns, 'away')
        rooms = dict(store.db.execute(f'select t.id,t.room from turns t join rooms r on r.id=t.room where t.active=1 and t.response is not null and coalesce(r.trashed,0)=0 and t.id in ({",".join("?" * len(turns))})', turns))
        return {t: 'gone' if t not in rooms else 'here' if rooms[t] == store.current else 'away' for t in turns}

    def drawn(self, turn, revision, chars):
        """The page says that this answer stands there."""
        v = self.drawings.open.get(turn); known = bool(v) and self.drawings.confirm(turn, revision, v['chars'] if chars == v.get('cut') else chars)
        if known: self.care.stood(turn, chars); self.s.keeper.shown(turn)
        return dict(known=known)

    def tick(self):
        """Once a second, only while a saved answer is not yet drawn in the open chat."""
        if self.ticking or not any(at == 'here' for at in self.inview(self.drawings.open).values()): return
        self.ticking = True
        def go():
            self.ticking = False
            for v in self.drawings.look(self.inview(self.drawings.open).get): self.s.keeper.tracks(v['turn']) or self.care.late(v['turn'], v['chars'])   # an answer that replywin.py knows is shown again from there
            self.tick()
        self.later(1, go)

    def act(self, x):
        """One checked message of the page: engine, engineSave, learn, chosen or seen."""
        if x['action'] == 'seen': return self.seen(x)
        if x['action'] == 'chosen': self.care.chosen(x['ask'], x['n']); return []
        reply = lambda **v: [{'dev': dict(id=x['id'], **v)}]
        try:
            args = contract.parse((x.get('data') or '{}').encode('utf-8', 'surrogatepass'), 1 << 16); self.path = x.get('path')
            for k in ('text', 'question'):
                if isinstance(args.get(k), str): args[k] = folder.out(args[k])[0]   # as in a message: before anything keeps it
            if x['action'] == 'learn': return reply(ok=self.learn.do(dict(op=x['op'], args=args)))
            return reply(ok=page.do(dict(op='export' if self.path else x['op'], args=args), self.page))
        except contract.Fault: return reply(error='That was not understood, so nothing was done.')
        except (page.Wrong, Problem, L['Refused']) as e: return reply(error=str(e))
        except Exception as e: noted(e); return reply(error='This could not be done. DENBOX AI goes on without it.')
        finally: self.path = None

    # ---- the answers of the person's model
    def notes(self, notes, q, x, slot, away):
        own = x.get('style') != 'Spoken' and not x.get('made') and (not x.get('replace') or bool(x.get('edit')))
        return self.learn.notes(notes, self.s.store.current, q, slot, away, fresh=own)

    def known(self, x):
        """Whether this message is answered from what was looked up for it before: asked again, or without a connection."""
        return self.learn.found() and (bool(x.get('replace')) or turnwin.TURN['ONLINE']['connected']() is False)

    def heard(self, turn, q, x, waited):
        """After the message was stored: what of it is meant for later."""
        own = (waited or x.get('style') == 'Spoken' or type(x.get('room')) is int) and not x.get('made') and (not x.get('replace') or bool(x.get('edit')))
        self.learn.heard(turn, q, typed=own, edit=x.get('replace') if x.get('edit') else None, put=x.get('typed') is not True)

    def begins(self, job):
        """An answer begins."""
        if not job.path: self.away.append(job.turn)
        self.care.asked(job.turn)
        if t := self.of(job): t.looped = True; self.later(WATCH, self.watch, job)   # answers.py itself ends an answer that goes round in circles, and says so

    def of(self, job): return self.care.turns.get(job.turn) if isinstance(self.care, Care) else None

    def watch(self, job):
        """While this answer is written: whether there is any sign of it."""
        if job is not self.s.answers.job: return
        if not self.s.keeper.tracks(job.turn): self.care.quiet(job, time.monotonic() - job.heard, 0)   # one looks after it, not two
        self.later(WATCH, self.watch, job)

    def step(self, v, job): self.care.step(v, job, job.turn)

    def ended(self, job, text):
        """The model is through with an answer. Gives the text to keep and how it ended, which is 'ours' when a repair ended it."""
        t = self.of(job)
        if t: t.text = job.text
        broke, stats, why = job.broke, dict(job.stats), job.why
        if why == llama.BROKEN and (self.sense()['pressure'] or 1) < 2: why = 'The model engine stopped in the middle of the answer.'   # it says of every end that memory may be short. Here the PC says whether it is
        result = dict(answer=text if job.whole else (why and 'Could not finish: ' + why) if not job.empty else 'The reasoning budget was reached' if stats.get('cut') else '', stats=stats if job.whole or stats.get('cut') else None, **(dict(broke=1) if broke else {}), **(dict(handoff=job.handed) if job.handed not in ('', 'answer') else {}))
        how = self.care.over(job, job.turn, result) or ''; b = self.app['breaker']
        if t: self.care.lost.pop(job.turn, None)   # answers.py keeps every word itself, so there is nothing to put back
        if job.circle is not None and t: t.did.append(dict(text='Ended an answer that repeated itself, and kept what it said before', by='code', state='done', at=time.time()))
        if job.path and how not in ('stopped', 'ours', 'handed', 'refused', ''): b.failed() if broke else job.repaired or b.worked()   # an answer that came only at the second try does not close it
        return (result['answer'], how) if how == 'ours' else (text, how)

    def kept(self, turn, text, stats):
        """answers.py has written this answer."""
        text = self.s.words.show(text); self.drawings.saved(turn, text); self.care.saved(turn, (text, None, stats))

    def done(self, job, text): self.care.kept(job.turn, dict(answer=text, stats=job.stats | dict(key=job.key)))
    def cannot(self, turn, e): self.care.cannot(turn, e)
    def halt(self): self.care.halt()
    def task(self, run, answer, unseen=''):
        """A looked-up message has ended, and how stands in its answer. unseen: its words, if they could not be looked up because there was no connection. Then the page offers to do it later."""
        self.care.task(run, 'done', answer)
        if unseen: self.learn.unseen(run['turn'], unseen)
    def follow(self, job):
        """While a message is looked up: whether it waits for a yes that nobody sees."""
        if job is not self.s.answers.job: return
        self.care.follow(); self.later(OFTEN, self.follow, job)

    def says(self, turn, text, typed):
        """Words of the person with which a task began."""
        if text.strip(): self.learn.hear(turn, text, put=typed is not True)

    def write(self, turn, row):
        """A repair writes an answer. In a temporary chat its words stay in memory."""
        s = self.s; room = s.store.db.execute('select room from turns where id=?', (turn,)).fetchone(); hidden = bool(room) and s.answers.temporary(room[0])
        s.answers.unsaved[turn] = s.words.hide(row[0]) if hidden else row[0], row[2] or '{}'; self.emits(s.answers.save)
    def quell(self, job): job.ours = True; job.stop()

    # ---- the PC and its models
    def sense(self):
        """Windows gives no word for pressure. As loaded.py: less than a sixteenth free is short, half of that is very short."""
        now, total = memory.free(); return dict(pressure=None if now is None or not total else 4 if now < total / 32 else 2 if now < total / 16 else 1, heat=None)

    def active(self):
        try: e = backends.chosen('text')
        except (backends.EngineError, OSError): return None
        return dict(e, key=e.get('path') or e.get('model'), runtime='llama' if 'path' in e else e['runtime'])

    def need(self, m): return 'the model', memory.need(memory.look(m['path']), self.s.answers.context) / 2 ** 30

    # ---- what enginelearn.py asks for
    def remembers(self, room):
        store = self.s.store; project, temp = store.db.execute('select project,temp from rooms where id=?', (room,)).fetchone(); who = store.character(room)
        return None if temp or who and store.character.__func__.__globals__['characters'].setting(store.prefs, who, 'memory') == 'Off' else project or ''

    def names(self): me = [os.environ.get(k) or '' for k in ('USERNAME', 'COMPUTERNAME')]; return L['names'](self.s.store.db, [n for n in me if n])
    def stays(self, room):
        """Why nothing of this chat may leave the PC, or ''. The check of cloud.py is asked, too, where its parts are in the app; they are not in one without cloud answers, and that is no reason against a question to the web."""
        db = self.s.store.db; why = servers.stays(db, room) or ('This chat holds an imported file, so nothing of it was sent.' if db.execute("select 1 from turns where room=? and kind='import'", (room,)).fetchone() else '')
        if why: return why
        try: cloud.shared()
        except cloud.Trouble: return ''
        return cloud.refused(db, room)
    def elsewhere(self, room): m = routes.decide(self.s.store.db, room, self.s.answers.models())['model']; return bool(m) and m.get('runtime') != 'llama'

    def door(self, event, stop):
        robots = macparts.load('robots.py')['Robots'](); return L['door'](turnwin.GATE, calm(macparts.load('pages.py')), turnwin.PUBLIC['Web'](), lambda: turnwin.BROWSE['Window'](lambda e: None, quiet=True), turnwin.BROWSE, macparts.load('sources.py')['barred'], robots, stop)

    def services(self):
        """Those that the person has connected already. No key is entered twice, and none is shown."""
        try: token = bool(cloud.token())
        except servers.Trouble: token = False
        m = self.active(); part = servers.shared(); return L['connected'](dict(connections=part['connections'], state=servers.state), token, [m] if m else [])

    @staticmethod
    def key(name):
        try: return servers.keys().get(cloud.ACCOUNT if name == 'huggingface' else name)
        except servers.vault.Trouble: return None

    def save(self, text):
        """The host has asked for the place in a window of Windows. Without one nothing is written."""
        if not self.path: return False
        try: places.write(self.path, text.encode('utf-8'), picked=True)
        except places.Refused as e: raise Problem(str(e)) from None
        except OSError: raise Problem('Could not save the file. Check free space and choose a folder where you may save.') from None
        return True

    def search(self, db, words, most, docs):
        """The passages of the person's documents, found as for a question."""
        return self.s.shelf.find(words, docs)[0][:most]

    # ---- the life of the app
    def look(self):
        """After everything that happens, at most every OFTEN seconds."""
        if time.monotonic() - self.times < OFTEN or self.over.is_set(): return
        self.times = time.monotonic(); self.care.look(); self.learn.tick()

    def failed(self, x, e):
        """An action of the page ended with an error."""
        self.care.fault(e, x)

    def opened(self):
        if not self.shown: self.shown = True; self.care.opened()

    def close(self):
        """Afterwards nothing here writes a file any more."""
        self.over.set(); self.care.end(); end = threading.Event(); self.learn.later(end.set); end.wait(5)


class Care(H['Care']):
    """enginehost.py's Care with the ways of this service. What is None is not on Windows: the page is drawn by the window of the app itself, there is no voice and no local service, and a download goes on by a press or by itself (download.py)."""
    reload_page = restart_voice = restart_service = safe_mode = clear_leftovers = make_file_again = resume = can_resume = resumed = resume_download = download_state = test_model = voice_listens = service_answers = file_state = None

    def __init__(self, side, left):
        self.side, self.s = side, side.s; super().__init__(side.app, left or dict(answers=[], tasks=[])); d = self.desk; d.all = {i: r for i, r in d.all.items() if i in WATCHED}; d._index()   # the page lists what is really watched here
        weigh = d._weigh
        self.desk._weigh = lambda r, e, now: r['id'] == SHOWN and self.s.keeper.tracks(e['turn']) or weigh(r, e, now)   # whether such an answer is shown again is decided in replies.py, and not a second time here

    def booked(self, rule, turn, mended):
        """What replywin.py did for an answer, so that the counts of the rule and “How this answer was made” know it."""
        d = self.desk; t = self.turns.get(turn)
        with d.lock:
            c = d.counts.setdefault(rule, dict(fired=0, mended=0, failed=0, last=0)); d.dirty = True
            if mended: c['mended'] += 1; d._put(d.all[rule], dict(origin='turn:%d' % turn, room=t.room if t else None, turn=turn, seen={}), 'mended', '')
            else: c['fired'] += 1; c['last'] = int(d.clock())
    def onmain(self, f): return self.side.onmain(f)
    def service(self, do): pass
    def row(self, turn): r = super().row(turn); return r and (self.s.words.show(r[0]), *r[1:])

    def told(self, v):
        try:
            if v['state'] in H['SAID'].get(v['rule'], ()) or v['rule'] in LINE and v['turn'] is not None and self.s.keeper.tracks(v['turn']): return
            g, text = self.g, v['say'].replace('macOS', 'Windows') + (' (%d more like this)' % v['more'] if v['more'] else ''); room = v['room']
            if room is not None and room != g['store'].current and (title := g['db'].execute('select title from rooms where id=? and trashed=0', (room,)).fetchone()): text = '“%s”: %s' % (title[0], text)
            q = self.desk.questions.get(v['ask']) if v['ask'] else None; does = [[n, o] for n, o in enumerate(v['options']) if q and q[2][n]]
            if not does: text = SHALL.sub('', text)   # no question without a button for it
            if does: self.notice = v['ask']
            self.side.emit(dict(engineSays=dict(text=text, ask=v['ask'] if does else None, options=does, offer=bool(does) and 'settled' not in q[2], **({} if does else self.way(v)))))   # offer: things to do, not answers to a question
        except Exception as e: self.desk.left['error'] += 1; noted(e)

    def way(self, v):
        """The button of a sentence that offers no repair, as enginehost.py chooses it: dict(help=an article) or dict(page=a page of Preferences). The page of this app makes the button itself (host/adapter.js)."""
        got = super().way(v)
        if not got: return {}
        do, name = re.fullmatch(r'\(\)=>(helpOpen|settings)\((".*")\)', got[1]).groups(); return {'help' if do == 'helpOpen' else 'page': json.loads(name)}

    def whose(self, turn):
        """'near' if a program on this PC answers this message, and 'far' for a cloud model."""
        def look():
            db = self.s.store.db; r = db.execute('select room from turns where id=?', (turn,)).fetchone(); m = r and routes.decide(db, r[0], self.s.answers.models(), None, turn)['model']
            return 'near' if m and m.get('runtime') in servers.shared()['KINDS'] else 'far'   # servers.py connects only to addresses of this PC
        return self.onmain(look)

    def tidy(self):
        if self.notice is not None and self.notice not in self.desk.questions: self.notice = None; self.side.emit(dict(engineSays=None))

    def look(self):
        try:
            g, now = self.g, time.monotonic(); job = bool(g['job'])
            if g['breaker'].state != 'DEGRADED': self.degraded = False
            if not self.disk or now - self.disk > 600: self.disk = now; self.say('mac.disk', 'app', free_gb=shutil.disk_usage('.').free / 1e9, leftovers=False, making=job)
            if job or self.engine_idle(): self.memory(job)
        except Exception as e: self.desk.left['error'] += 1; noted(e)

    @H['safe']
    def follow(self):
        now, run = time.monotonic(), self.g['agent'].run; ask = run and run.get('waiting')
        if not ask: self.waited = None; return
        if not self.waited or self.waited[0] != (run['id'], ask['ask']): self.waited = (run['id'], ask['ask']), now
        o = 'task:%d' % run['id']; self.say('approval.waits', o, revision=self.again(o), turn=run.get('turn'), seconds=now - self.waited[1], here=self.side.on)

    def own(self, turn):
        """Whether a model that DENBOX AI runs itself would answer this message now."""
        def look():
            db = self.s.store.db; r = db.execute('select room from turns where id=?', (turn,)).fetchone(); way = r and routes.decide(db, r[0], self.s.answers.models(), None, turn)
            return bool(way and way['model']) and not way['why'] and way['model'].get('runtime') == 'llama'
        return self.onmain(look)

    def begin(self, turn, parent, still, make, shorter=False):
        """Asks by itself, as a button of the page would: answers.ask() looks at everything as ever."""
        s, person, no = self.s, getattr(self.here, 'person', False), self.M.NotDone
        def go():
            if still() is not True: return False
            if not person: raise no('not twice')   # the one second try of a message is decided in replies.py, and has been made or refused by now
            row, a, store = self.newest(turn), s.answers, s.store
            if not row or a.job or s.chat.agent.busy() or s.fetch.testing or s.asleep or s.gone or self.g['quitting'].is_set(): raise no('busy')
            if self.g['breaker'].state == 'DEGRADED' and not person: raise no('degraded')
            if not self.own(turn): raise no('not here')
            here, x = store.current, dict(make(row), action='ask', plain=1); x['q'] = s.words.show(x['q'])
            try:
                self.here.parent, store.current = parent, row[1]
                if shorter: a.along = lambda slot, own: ([], [], [])   # the model gets this message alone, and the page says below the answer that older ones were left out
                try: a.ask(x)
                except Exception: store.db.rollback(); raise
            finally:
                self.here.parent, store.current = None, here
                if shorter: del a.along
            if not a.job: raise no('refused')
            self.side.again(); return a.job.turn
        return self.onmain(go)

    def engine_answers(self):
        """One short answer of the chosen model, loaded anew. Only after a press, and never beside an answer."""
        s, m, done = self.s, self.side.active() or {}, queue.SimpleQueue(); loaded = s.answers.loaded
        if self.g['job'] or s.fetch.testing or not m.get('path'): return None
        def run():
            model = None
            try: model = guard.Model(m['path'], s.answers.context); model, _ = loaded.get(m['path'], s.answers.context, lambda t: None, model); done.put(bool(''.join(p.text for p in model.stream(HELLO, 40) if not p.thought).strip()))
            except Exception as e: done.put(None if isinstance(e, llama.Stopped) else False); loaded.unload()
        loaded.do(run)
        try: well = done.get(timeout=TRY)
        except queue.Empty: return None
        if well: self.onmain(self.g['breaker'].worked); self.degraded = False
        return well


def ordinary(kept=[]):
    """The words of what the engine is told by the app itself: its instructions, the rules and the repairs. enginectx.py counts a word that it does not know as if its letters were thrown together. On the Mac the long list of
    abilities has these words, too; the list of this app is short, and without them half of a request would be left out as too long. What was really read is in the evidence of engines/demos.py."""
    if not kept: kept.append(frozenset(re.findall('[a-z]+', ' '.join([macparts.inner('instructions.txt').read_text('utf-8'), (macparts.HERE / 'triggers.json').read_text('utf-8'), *macparts.load('mend.py')['ABOUT'].values()]).lower())))
    return kept[0]


class Mind(H['Mind']):
    """enginehost.py's Mind with builtin.py below it, which has the container, the files kept from before an update, the times of this PC and the way in which the engine yields."""
    def __init__(self, care):
        self.s = care.s; super().__init__(care)
        self.pace, self.broker = self.P.Pace(time.monotonic, 'This PC'), self.R.Broker('.', self, system='windows')

    def open(self):
        try: self.take(self.s.builtin.found())
        except Exception as e: self.care.desk.left['error'] += 1; noted(e)

    def take(self, at):
        with self.guard:
            if at['ok'] and self.failed(at) and not at['kept'] and self.s.builtin.other(): self.s.builtin.fails(); at = self.s.builtin.found()
            if at['ok'] and self.failed(at): at = dict(at, ok=False, kind='fails', say=builtin.SAYS['broken'])
            if not at['ok'] and at['kind'] != 'absent': self.care.say('model.damaged', 'engine', ours=True, inner=True, whole=at['kind'] == 'fails')
            if not at['ok']: self.brain, self.at = None, at; return
            self.passed = tuple(n for n in at['manifest']['models'][0]['passed'] if n in WATCHED)   # the rules of this app in which this model has shown that it helps. For any other it is not asked
            now = lambda: dict(system='windows', online=self.care.online(), off=self.off(), also=[]); book = self.X.Book(self.list(at)); book.known |= ordinary(); context = self.X.Context(book, now, memory=self.remembers)
            self.book = self.X.Context(self.helps(at), now, memory=self.remembers); self.brain, self.at = self.s.builtin.brain('.', build=context.build, pace=self.room), at

    def off(self): got = super().off(); return got + ['feature.browse'] * ('feature.web_page' in got)   # one more name for it in the list of this app

    @staticmethod
    def list(at): return None if at['kept'] else at['items'].get('abilities') or None   # the kept engine is one of an earlier version, and what the app can do is that of this one

    def helps(self, at):
        """The articles of the help alone. What the engine points to there stands before the person, and the other lines of that list say what was tried, for whoever makes the app."""
        book = self.X.Book(self.list(at)); only = {i: r for i, r in book.lines.items() if r['kind'] == 'help'}; book._index(only, book.known); book.lines = only; return book

    def asked(self, room): return [] if self.care.onmain(lambda: self.s.answers.temporary(room)) else super().asked(room)   # what stands in a temporary chat is for its own model only

    def mark(self, at):
        """As in enginehost.py; the instructions of this app lie beside its files."""
        x = at['manifest']['models'][0]; words = at['items'].get('instructions') or macparts.inner('instructions.txt')
        return hashlib.sha256(json.dumps([x['sha256'], (x['adapter'] or {}).get('sha256'), self.F.digest(words)]).encode()).hexdigest()

    def proven(self):
        """As in enginehost.py: after an update the engine has to give one decision of its own before it is trusted. One that is damaged, or that fails twice, gives way to the kept one in the same moment. builtin.py keeps
        a new one after its first decision, and knows how long one takes on this PC."""
        if time.monotonic() < self.rest: return False
        while self.brain:
            at, brain = self.at, self.brain; mark, had = self.mark(at), brain.record().get('worked')
            for _ in range(2):   # an engine that ended once by itself is no bad one
                v = True if brain.here() is None and had == mark else brain.decide(dict(H['TRY']), time.monotonic() + self.s.builtin.limit(), self.now)
                if v or v.kind not in ('broken', 'format') or brain.bad.get('4b'): break
            if v:
                if v is not True: self.write(worked=mark)
                return True
            if v.kind not in ('broken', 'format') or v.took.get('unread'): return False   # stopped, too late, no room, or a file that cannot be read now: that says nothing about the engine
            if brain.bad.get('4b'): self.settle()
            else:
                if v.kind == 'broken' and (self.care.side.sense()['pressure'] or 1) > 1: return False   # memory is short: whoever ends now says nothing about itself
                if not self.fell(at, v.kind == 'format'):
                    if at['kept'] or not self.s.builtin.other(): brain.leave(); self.rest = time.monotonic() + H['DOUBT']; return False   # nothing else is there: once more after some minutes
                    self.aside_.add(mark)   # until the next start
                brain.leave(); self.open()
            if self.brain and self.at['path'] == at['path']: return False
        return False

    def settle(self):
        """Damaged files are not used any more: builtin.py then takes the ones from before the update, if there are any."""
        if self.brain and self.brain.bad.get('4b'): self.s.builtin.damaged(); self.leave(); self.open()

    def due(self, now): return False   # builtin.py reads the files in full once, after the first answer

    def room(self, level, gb):
        """The word of the pace, and then that of builtin.py, which counts the memory as for every model here."""
        ok, why, context = super().room(level, gb); well, short = self.s.builtin.pace(level)
        return ok and well, why if not ok else short if not well else why, min(context or builtin.WINDOW, builtin.WINDOW)

    def obey(self):
        """When the person wants something, builtin.py gives up what is being decided, and the model stays. It goes when the pace says so."""
        if self.job and any(o.do in ('leave', 'end') for o in self.pace.watch().values()): self.leave()

    def leave(self):
        """Not on the thread that has to go on: until the memory is free takes a moment, and loaded.py waits for that itself before it loads."""
        if self.now: self.now.set()
        if self.brain: threading.Thread(target=self.brain.leave, daemon=True).start()
        self.over()

    def view(self):
        v = self.s.builtin.view()
        if v['state'] == 'resting' and time.monotonic() < self.rest: return dict(v, state='broken', why='It ended by itself. It is tried again in some minutes.')
        return dict(v, why=self.at['say']) if self.at and self.at['ok'] and self.at['kept'] and not v['why'] else v


real.update(Pulse=Pulse, Mind=Mind)
def leftover():
    """What was open when the app ended. A history that cannot be read is no matter of this: store.py looks at it next, and the app opens all the same."""
    try: return H['leftover']()
    except ValueError as e: noted(e); return None
