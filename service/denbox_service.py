"""The DENBOX AI service: keeps the chats and answers the page.   python -I -X utf8 denbox_service.py <store.py>

The host starts it with the data folder as the current folder. It speaks only through its own standard input and output
(contract.py), opens no port, and ends when the host closes the input or is gone. It starts no other program before the first
request, and then only the model engine (guard.py) and, for a restore, a short trial of the chats in the backup (backup.py), so everything it ever starts is inside the host's Job Object.
"""
import json, os, pathlib, platform, queue, re, shutil, sqlite3, sys, threading, traceback

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))   # -I leaves this folder out
import answers, attach, backends, backup, builtin, chatfiles, cloud, compcontrol, contract, danger, doctor, door, download, enginewin, flight, folder, guard, hardware, health, hub, knowledge, ledgerwin, linkedwin, memory, nearwin, orders, places, private, replywin, restdesk, restwin, routes, scenewin, servers, skydive, spare, turnwin, windows as system

DATA = ('backupMake', 'backupStop', 'backupRestore', 'restoreConfirm', 'restoreCancel', 'removeInfo', 'removeConfirm')
CATALOGUE = ('recommend', 'search', 'details', 'source')   # what the page asks about models on Hugging Face
FETCH = ('download', 'pause', 'resume', 'cancel', 'discard', 'check', 'use', 'firstrun', 'autooff')   # download.py
PROGRAMS = ('serverconnect', 'servermodels', 'useserver', 'serverforget')   # and about Ollama and LM Studio
CLOUD = ('token', 'cloudmodels', 'cloudproviders', 'usecloud', 'consent')   # and about cloud models (cloud.py)
MODEL = {'modelPick': 'import', 'modelCheck': 'doctor', 'modelReport': 'doctorSave'}   # the page's name for what a picked file is for
ENGINE = ('engine', 'engineSave', 'learn', 'chosen', 'seen')   # what the page says to the built-in engine (enginewin.py)
READING = (*ENGINE, 'load', 'askStatus', 'snapshot', 'undrawn', 'beat', 'unsent', 'pref', 'find', 'draft', 'library', 'feedback', 'typing', 'more', 'net', 'agent', 'health')   # after these no message can be gone
SHOW = 'Show me one file, and I name the others the same way. Your originals stay as they are.'
WINDOW = 'Choose the window for this, and start it. You agree before anything is pressed or typed.'
UNOPENED = 'Closed. It was not started.'
RPC = ('dev', 'agent', 'models', 'health', 'tools', 'hands', 'engine', 'engineSave', 'learn', 'replyonline')   # the page waits for an answer with the same id
UNSAYABLE = ValueError, TypeError, RecursionError   # what a page can raise that cannot be written as a line. An error of the pipe is none of them: then the host is gone
TYPED = 60_000   # characters of a text in the message box that are kept. It cannot be sent before it is shorter, and the page shows how long it is
LICENCES = 'The licences of everything in DENBOX AI are in the folder “licences”, in the folder where DENBOX AI is installed.'
CLEANED = ('Your chat history had parts that DENBOX AI does not write. They were taken out or written anew, and what you had switched on is off. Chats, files and notes stay. '
           'If you use cloud models, agree to them again.')
NO_TOOLS = dict(links=[], plugins=[], skills=[], log=[], samples=[], project='')   # the page asks for this list at every start


class Unopened(BaseException):
    """The chats were closed and cannot be opened again. Nothing can go on, so nothing below may catch it."""


def renamed_for(store, turn):
    """A chat is named after its first question. When that message is deleted, its words do not stay as the name, which would also go out in an export."""
    db = store.db
    row = db.execute('select room,slot from turns where id=?', (turn,)).fetchone()
    if not row or row[0] != store.current: return   # nothing is deleted then
    title = db.execute('select title from rooms where id=?', (row[0],)).fetchone()[0]
    prefix = re.match('(?:Branch · |Copy of )*', title)[0]   # as copies of a chat are named
    named = lambda q: ' '.join((q or '').split())[:58]
    if not any(made and title == (prefix + made)[:64] for made in (named(q) for q, in db.execute('select question from turns where room=? and slot=?', row))): return
    rest = db.execute('select question from turns where room=? and slot<>? and active=1 order by slot limit 1', row).fetchone()
    db.execute('update rooms set title=? where id=?', ((prefix + named(rest[0]))[:64] if rest and named(rest[0]) else 'New chat', row[0]))


class Service:
    def __init__(self, store):
        self.path, self.unpacked, self.gone = pathlib.Path(store).resolve(), None, False   # what is in a checked backup; whether the page still shows the data before a change
        self.asking = threading.BoundedSemaphore(4)   # questions to Hugging Face at the same time
        self.calling = threading.BoundedSemaphore(4)  # and to other programs on this PC, or about the account for cloud models
        self.look = None      # the timer of a question that waits for a model
        self.woken = None     # the timer after which watches go on
        self.asleep = None    # the timer that runs from the moment before the PC sleeps until it is awake again
        self.work = None      # the backup that is being made or checked
        self.checked = self.report = None   # the path of the last checked model, for `again`, and what was found
        self.near = []        # the programs that had a window at the last question (nearwin.py)
        self.later = None   # serve() sets it: takes a function that the first thread is to do, and sends the page what that returns
        self.open()

    def open(self):
        guard.take_back()   # first of all: a removal that goes on here must not take the record along
        restored = os.path.lexists(backup.PLAN)   # then the chats are others from now on, and their numbers say nothing about what was done before
        self.told = backup.resume()
        for name in ('artifacts', 'drafts'): pathlib.Path(name).mkdir(exist_ok=True)
        left = enginewin.leftover()   # before the history is opened, which closes what was open
        self.store, self.set_aside, self.since = system.store(self.path)
        # The files of messages carry their numbers. A history that is new, or older than the files, would give a number again: then the file cannot be added, and an old message shows a wrong one.
        used = max((int(m[1]) for f in os.listdir('artifacts') if (m := re.fullmatch(r'Harbor-(\d{1,12})\..+', f))), default=0)
        was = str(self.store.prefs.get('lastturn'))
        if used > (int(was) if was.isascii() and was.isdigit() else 0): self.store.prefs['lastturn'] = str(used)   # store.next_turn() goes on from here
        self.book = ledgerwin.Ledger(() if restored else [r[0] for r in self.store.db.execute('select id from rooms')])   # what became of every step that matters. One record for the gate, the steps in other programs, the files and replywin.py; enginewin.py sees to it that the names go with their chat
        self.book.compare(self.store)
        self.words = private.Words()
        self.shelf = knowledge.Shelf(lambda do: self.later(do))
        self.shelf.own(self.store)   # also after a restore, which opens everything anew
        self.desk = attach.Desk(self.store, lambda do: self.later(do))
        self.answers = answers.Answers(self.store, self.words, lambda do: self.later(do), self.desk, self.shelf, lambda: self.fetch.listing(backends.listing()), self.record)
        self.fetch = download.Download(lambda do: self.later(do), self.answers.loaded)
        self.builtin = self.answers.loaded.beside = builtin.Engine(busy=lambda: self.answers.loaded.coming, waits=lambda: bool(self.answers.job) or self.answers.loaded.wanted(),
            told=lambda v: self.later and self.later(lambda: [dict(ownEngine=v)]))   # the built-in engine. Nothing is read or started before something asks it, and what the person asks for goes first
        self.linked = linkedwin.Linked(self.store, lambda do: self.later(do), self.desk, self.answers, self.path.with_name('linked.py'))
        self.scenes = scenewin.Scenes(self.store, lambda do: self.later(do), self.answers, self.linked, self.path.with_name('scene_store.py'))
        self.comp = compcontrol.Control(self.store, lambda do: self.later(do), self.answers, self.linked, self.book)
        self.rest = restwin.Rest(self.store, lambda do: self.later(do), self.answers, self.linked, self.comp)
        self.chat = self.answers.chat = turnwin.Chat(self.store, lambda do: self.later(do), self.answers, self.desk, book=self.book, around=self.situation)
        self.rest.desk.x.ledger = self.book
        flight.meter = self.meter = flight.Meter(lambda v: self.later and self.later(lambda: [dict(net=v)]))
        self.chat.task, self.chat.rests, self.chat.leave, self.chat.hold, self.comp.finished = self.window, self.rests, self.unopened, self.comp.hold, self.windowed
        self.chat.running, self.comp.released = lambda: self.comp.task if self.comp.task and not self.comp.task.testing else None, lambda turn, task, text: answers.out(text, self.chat.ofatask(turn, task))
        self.comp.stepped = lambda turn: self.later(lambda: self.keeper.asks_ledger(turn) or [])   # a step in another program stands under its message: the logic of the replies sees it at once
        self.typed, self.fresh = {}, False   # text in the message box that has not been saved yet, per chat; whether it came after the last try
        self.keeper = self.answers.keeper = replywin.Keeper(self)   # before the engine, which tells it what the page has drawn
        self.engine = self.answers.engine = enginewin.Side(self, left); self.keeper.left_open()

    def act(self, x):
        """Does one checked request and returns what the page is to receive."""
        action, store = x['action'], self.store
        if self.gone and action != 'load': return []   # sent before the page was loaded again
        if action == 'models' and x.get('op') in ('list', 'routes', 'route', 'remove', 'fit', 'import', 'doctor', *CATALOGUE, *FETCH, *PROGRAMS, *CLOUD) or action in MODEL: return self.models(x)
        if action in contract.RULES['unavailable']: return self.refuse(x)
        if action in ENGINE: return self.engine.act(x)
        if action == 'sleep':
            if self.asleep: self.asleep.cancel()
            def awake():
                self.asleep = None
                return []   # and after this, as after everything, waiting() looks again
            self.asleep = threading.Timer(download.AWAKE, lambda: self.later(awake))
            self.asleep.daemon = True
            self.asleep.start()
            self.fetch.rest()
            if self.comp.task: self.comp.task.stop('sleep')
            self.rest.stop()
            self.builtin.leave()
            return self.answers.rest() + self.chat.asleep()
        if action == 'beat': return []   # the window asks whether anybody is here
        if action == 'askStatus': return [self.votes(p) for p in self.keeper.status(x['mid'])]
        if action == 'snapshot': return [self.votes(store.packet())]
        if action == 'undrawn': self.keeper.feed(x['turn'], 'undrawn', why='render'); return []
        if action == 'replyDo': return [self.votes(p) for p in self.keeper.press(x)]
        if action == 'net': return [dict(net=self.meter.view())]
        if action == 'agent': return [self.votes(p) for p in (self.boxes(x) if x['op'] in ('restover', 'compover', 'compagain') else self.chat.act(x))]
        if action == 'health' and x['op'] in ('flight', 'folder', 'ready'): return getattr(self, x['op'])(x)
        if action in ('health', 'healthReport'): return health.act(store.db, x, busy=bool(self.answers.job)) or self.refuse(x)
        if action == 'opened': return [dict(opened=1)]   # the page asks this after `new`, `branch` and `select`; answers come in order, so those are done by now
        if action == 'about': return [dict(about=self.about())]
        if action == 'licences': return [dict(notice=LICENCES)]
        if action in DATA:
            try: return self.data(x)
            except places.Refused as e: return [dict(notice=str(e))]
        if action == 'stop': return self.answers.stop() or []
        if action in ('linked', 'scene') and x['op'] == 'delete': spare.drop()   # for good, as what spare.FOR_GOOD names
        if action in ('linked', 'linkedSource', 'linkedSave'): return [self.votes(p) for p in self.linked.act(x)]
        if action in ('scene', 'scenePart', 'sceneImport', 'sceneSave'): return self.scenes.act(x)
        if action in ('compControl', 'compPlan', 'compStop', 'compResult'): return self.comp.act(x)
        if action in ('rest', 'restPick', 'restFolder', 'restRule', 'restSeen'): return self.rest.act(x)
        if action == 'allowChat':
            chatfiles.allow(store, x['id'])
            return [dict(notice='Allowed. Send or export it once more.')]
        if action in ('cloudYes', 'cloudNo', 'cloudFiles'):
            agreed = self.answers.agreed(x)
            if not agreed: return [] if action == 'cloudNo' else [dict(notice=cloud.CLOSED)]
            x, yes = agreed
            try:
                with self.keeper.taking(x): pages = self.question(x, yes)
                return [self.votes(p) for p in pages + self.keeper.answer(x, pages)]
            except Exception as e: return self.failed(x | dict(action='cloudYes') if x.get('waited') else x, e)   # what was typed goes back into the message box, and what waits goes on waiting
        if action == 'ask':
            self.near = nearwin.listed(x.pop('apps', None))   # only the host adds it, and nothing keeps it with the question
            if (had := self.keeper.known(x)) is not None: return [self.votes(p) for p in had]   # it came before
            if (said := self.keeper.itself(x)) is not None: return said
            with self.keeper.taking(x): pages = self.masked(x | dict(q=self.whole(x.get('q'), 1, x.get('replace'))))
            return [self.votes(p) for p in pages + self.keeper.answer(x, pages)]
        if action in ('knowledge', 'knowledgeAdd'): return self.shelf.act(x, store)
        if action == 'stage': return self.desk.picked(x['paths'])
        if action == 'stageData': return self.desk.part(x)
        if action == 'unstage': return self.desk.remove(x['id'], x['room'])
        if action == 'saveText': x = x | dict(text=self.whole(x.get('text'), 2))
        if action in contract.RULES['picked']: return [self.votes(p) for p in chatfiles.act(store, x, self.words.show)]
        if action == 'unwait':   # Edit and Take back, at a question that waits
            waits = store.unwait() if x['room'] == store.current else None
            return [self.votes(store.packet()), dict(unwaited=dict(waits, edit=x.get('edit') is True))] if waits else [dict(notice='That question is being answered already.')]
        if action == 'unsent':   # Return while an answer is written: the text waits in the page, and nothing has read it
            return ([dict(help=True)] if danger.danger(x.get('text')) else []) + (self.keeper.asked(x) or self.chat.heardno(str(x.get('text') or '')[:12000]))   # a “no” counts at once. “Stop” is more than a no: it ends everything that is under way, and comes first
        if action == 'typing':
            if x['id'] == store.current: self.typed[x['id']], self.fresh = folder.out(x['text'][:TYPED])[0], True
            return []
        if action == 'load':
            said = self.beside(self.fetch.go_on)   # what was begun before the app was closed
            self.scenes.parts.clear()   # the page that was sending them is gone
            if self.comp.task: self.comp.task.stop('page')
            self.rest.stop()
            said += self.beside(lambda: self.keep(True))   # the page is new, also after Reload or a crash of its own: what was typed last comes back with it
            if not self.woken:   # what is watched goes on, after the chats are there
                self.woken = threading.Timer(6, lambda: self.later(self.chat.resume))
                self.woken.daemon = True
                self.woken.start()
            damaged, since, done, self.set_aside, self.since, self.told, self.gone = self.set_aside, self.since, self.told, None, None, None, False
            told = {'stay': 'back', 'notice': system.came_back(since, damaged)} if since else {'setAside': damaged}   # `stay`: until the person has read it
            off, store.cleaned = store.cleaned, False
            page = store.packet()
            page['rooms'] = [(*r[:10], self.typed[r[0]], *r[11:]) if r[0] in self.typed else r for r in page['rooms']]   # what could not be saved just now
            self.engine.opened()
            return [self.votes(page)] + ([told] if since or damaged else []) + ([dict(stay='switchedoff', notice=CLEANED)] if off else []) + ([dict(stay='data', notice=done)] if done else []) + ([dict(backupBusy=True), *self.work.page()] if self.work else []) + said + self.beside(self.need)
        if action == 'promptSave' and x.get('id') and not store.db.execute('select 1 from prompts where id=?', (x['id'],)).fetchone():
            return [dict(promptResult=x.get('request'), promptError='This prompt was removed. Save again to make a new copy.', missingPrompt=True)]
        if str(x.get('project') if action in ('new', 'branch') else x['value'] if action == 'update' and x['key'] == 'project' else '').startswith('Case: '): return [self.votes(store.packet()), dict(notice=answers.CASES + ' Nothing was changed.')]
        if action in spare.FOR_GOOD: spare.drop()
        if action == 'draft' or action == 'update' and x['key'] in ('title', 'instructions'):
            field = 'text' if action == 'draft' else 'value'
            if action == 'draft': x = x | dict(text=folder.out(x['text'])[0])   # no card number and no code waits on the disk
            if self.answers.temporary(x['id']): x = x | {field: self.words.hide(str(x[field])[:TYPED if action == 'draft' else 12000])}
        if action == 'more' and x.get('turn'):   # the page wants to show this message: all that is needed for it, at once
            store.limit = max(store.limit, store.db.execute('select count(*) from turns where room=? and active=1 and slot>=(select slot from turns where id=? and room=?)', (store.current, x['turn'], store.current)).fetchone()[0])
        if action == 'deleteMessage': renamed_for(store, int(x['id']))
        if action == 'memoryClear': self.engine.learn.clear()   # first: if the app ends in between, the notes that are still there say that it is not done
        result = store.manage({k: v for k, v in x.items() if v is not None})   # a missing field and null mean the same
        if action == 'draft':
            self.typed.pop(x['id'], None)
            if len(x['text']) > 12000:   # more than one message holds, and the store would keep only the beginning
                with store.db as db: db.execute('update rooms set draft=? where id=?', (x['text'][:TYPED], x['id']))
        if action == 'feedback': result['feedbackRoom'] = store.current
        if action == 'promptSave' and x.get('request') is not None: result['promptResult'] = x['request']
        return [self.votes(result)] if result else []

    def beside(self, do):
        """What `load` does besides the page. The chats are shown also when it fails, and the reason with them."""
        try: return do() or []
        except (OSError, sqlite3.Error, ValueError) as e: return self.failed(dict(action='load'), e)

    def masked(self, x):
        """A message before anything keeps it or reads it: without card numbers and codes. Then what DENBOX AI answers itself, or the question."""
        x['q'], left = folder.out(x.get('q') or '')
        note = [dict(notice=folder.leftout(left))] if left else []
        alone = x.get('q').strip() and not any(x.get(k) for k in ('files', 'waited', 'replace', 'skill', 'made')) and x.get('room') in (None, self.store.current) and not self.answers.job
        if not alone or x.get('plain'): return note + self.question(x)
        if (task := skydive.opening(x['q'])) is not None and not orders.refused(x['q']): return note + self.window(self.asked(x), task)   # words that ask for a task in another program
        if orders.meant(x['q']) and orders.certain(x['q']): return note + self.window(self.asked(x), x['q'].strip())   # a program is named, and the work can only be done there
        if own := self.chat.itself(x['q']):
            text, pages = own
            return note + self.chat.write(self.asked(x), text, dict(mode='Chat', chat=dict(clauses=[dict(text=text, places=[])], places=[], open=[], remarks=[]))) + pages
        if (pages := self.chat.atonce(x['q'], lambda q: self.asked(dict(x, q=q)))) is not None: return note + pages
        return note + self.question(x)

    def asked(self, x):
        """The message of the person, which DENBOX AI answers itself. Its number."""
        with self.store.db as db:
            turn = self.store.insert(self.words.hide(x['q']) if self.answers.temporary(self.store.current) else x['q'], kind='agent', commit=False)
            db.execute("update rooms set draft='' where id=?", (self.store.current,))
        self.typed.pop(self.store.current, None)
        self.engine.says(turn, x['q'], x.get('typed'))
        return turn

    def over(self, kind):
        """One box of a kind at a time: those in earlier messages are closed."""
        with self.store.db as db:
            for i, s in db.execute("select id,stats from turns where kind='agent' and stats like ?", ('%%"%s"%%' % kind,)).fetchall():
                v = json.loads(s)
                if isinstance(v.get(kind), dict) and not v[kind].get('over'): db.execute('update turns set stats=? where id=?', (json.dumps(v | {kind: v[kind] | dict(over=1)}), i))

    def rests(self, turn):
        """The panel for “do the rest” stands in this message."""
        self.over('rest')
        with self.store.db as db: db.execute("update turns set kind='agent' where id=?", (turn,))
        return self.chat.write(turn, SHOW, dict(rest=dict(over=0)))

    def unopened(self, turn):
        """Closes the panel of a message in which nothing was started."""
        return self.windowed(turn, UNOPENED)

    def window(self, turn, task):
        """A task in a window of another program: its panel stands in this message (docs/COMPCONTROL.md). Nothing is read or pressed before the person starts it."""
        if self.comp.task: return self.chat.write(turn, linkedwin.BUSY, dict(mode='Computer', win=dict(over=1, text=task)))
        self.over('win')
        with self.store.db as db: db.execute("update turns set kind='agent' where id=?", (turn,))   # the model handed it over: until now it was a message like any other, and those have no panel
        self.comp.turn = turn
        return self.chat.write(turn, WINDOW, dict(mode='Computer', win=dict(over=0, text=task[:compcontrol.TASK]))) + [dict(comp=dict(opened=task[:compcontrol.TASK]))]

    def situation(self, message=''):
        """What is known about this PC and the open chat when a message comes, for whoever sorts it (nearwin.py). Nothing is opened, and no window and no file is read."""
        no = linkedwin.BUSY if self.comp.task else self.comp.choice()['why']
        return self.words.show(nearwin.situation(self.store, self.book, self.near, message, no, self.comp.task and self.comp.task.message))   # a chat that is not kept has its words only in memory

    def windowed(self, turn, text):
        """What came of the task stays as the text of its message. The box is closed."""
        v = self.box(turn, 'win')
        if not v: return []
        host = self.chat.hostline(self.chat.ofatask(turn, v['win'].get('text') or ''), text) if text != UNOPENED else None
        return self.chat.write(turn, text, v | dict(win=v['win'] | dict(over=1)) | (dict(host=host) if host else {}))

    def box(self, turn, kind):
        row = self.store.db.execute("select stats from turns where id=? and kind='agent'", (turn,)).fetchone()
        try: v = json.loads(row[0]) if row else {}
        except (TypeError, ValueError): v = {}
        return self.words.show(v) if isinstance(v.get(kind), dict) else None

    def boxes(self, x):
        """Closing the box in a message, or opening the one for a window once more."""
        turn, op = x.get('turn') or 0, x['op']; kind = 'rest' if op == 'restover' else 'win'
        say = lambda **v: [{'dev': dict(id=x['id'], **v)}] if contract.whole(x.get('id')) else []
        v = self.box(turn, kind)
        if not v: return say(error='That message is not there any more.')
        if op == 'restover':
            if (self.rest.desk.busy or {}).get('copying'): return say(error='The copies are being made. Wait a moment, or press Stop first.')
            return say(ok=True) + self.chat.write(turn, self.rest.desk.outcome(), v | dict(rest=dict(over=1)))
        if self.comp.task: return say(error=linkedwin.BUSY)
        if op == 'compagain': return say(ok=True) + self.window(turn, v['win'].get('text') or '')
        return say(ok=True) + (self.unopened(turn) if not v['win'].get('over') else [])

    def flight(self, x):
        """Only the person turns it. It can take some seconds until all is closed, so it is done beside the chats."""
        def answer(**v): return [{'dev': dict(id=x['id'], **v)}] if contract.whole(x.get('id')) else []
        what = {k: x[k] for k in ('on', 'others') if x.get(k) is not None} | (dict(group=(x['group'], x.get('may') is True)) if x.get('group') else {})
        if not what: return answer(ok=flight.look())
        def run():
            try: v = answer(ok=flight.turn(**what))
            except (OSError, ValueError): v = answer(error='Flight mode could not be changed. Check free space and try again.')
            self.later(lambda: v)
        threading.Thread(target=run, daemon=True).start()
        return [dict(flight=dict(flight.look(), on=True, left=[], turning=True))] if what.get('on') else []

    def folder(self, x):
        """The Secure Folder. Only from Preferences; no chat, search, export or backup gets anything of it."""
        safe, do, id = self.chat.safe, x.get('do'), x.get('id')
        if not contract.whole(id): return []
        try:
            v = {}
            if do == 'still': return [{'dev': dict(id=id, ok=dict(state='open' if safe.opened else 'closed' if safe.exists else 'off', left=safe.left))}]   # the page asks by itself; that is no use of the folder
            if do == 'on': safe.on()
            elif do == 'open': safe.open()
            elif do == 'close': safe.close()
            elif do == 'keep': pairs = x.get('values') or []; safe.keep(dict(zip(pairs[::2], pairs[1::2])), turnwin.webforms()['DETAILS'])
            elif do == 'forget': safe.forget(x.get('kind'), x.get('which'))
            elif do == 'wipe' and safe.wipe()['left']: v = dict(notice='The folder is removed. Its key could not be taken out of Windows; without the folder it opens nothing.')
            return [{'dev': dict(id=id, ok=self.chat.folderview() | v)}]
        except folder.Closed as e: return [{'dev': dict(id=id, error=str(e))}]
        except OSError as e:
            print('folder:', type(e).__name__, file=sys.stderr, flush=True)
            return [{'dev': dict(id=id, error='This could not be saved. The disk may be full.')}]

    def ready(self, x):
        """“Ready without internet?”: only what was looked at just now."""
        def row(key, name, state, text, do=None, label=None, online=False): return dict(key=key, name=name, state=state, text=text, fix=dict(do=do, label=label, online=online) if do else None)
        rows = []
        try:
            m = backends.chosen('text'); own = 'path' in m
            here = own and os.path.isfile(m['path'])
            rows.append(row('model', 'A model that answers', 'yes', 'It is on this PC.') if here else row('model', 'A model that answers', 'no', 'Its file is not there any more.', 'models', 'Open Models') if own else
                        row('model', 'A model that answers', 'unknown', 'The chosen model belongs to another program. DENBOX cannot see whether that program needs the internet.', 'models', 'Open Models'))
        except (backends.EngineError, KeyError): rows.append(row('model', 'A model that answers', 'no', 'No model is chosen.', 'catalogue', 'Browse AI models', True))
        try: n = len(self.shelf.view()['docs'])
        except Exception: n = None
        if n: rows.append(row('knowledge', 'Knowledge', 'yes', 'One document is in it.' if n == 1 else f'{n} documents are in it.'))
        elif n == 0: rows.append(row('knowledge', 'Knowledge', 'unknown', 'Nothing is in it yet, so there is nothing to search.', 'knowledge', 'Open Knowledge'))
        return [{'dev': dict(id=x['id'], ok=dict(rows=rows))}] if contract.whole(x.get('id')) else []

    def question(self, x, yes=None):
        had = self.store.waits()
        pages = self.answers.ask(x, yes)
        began = self.store.waits() and not had   # it waits for a model from now on
        room, box = self.store.current, x.get('room') is not None and not (x.get('replace') and not x.get('edit'))
        if not x.get('waited') and (began or self.answers.job) and (box or self.typed.get(room, '').strip() == (x.get('q') or '').strip()): self.typed.pop(room, None)   # it is a message now, no draft any more
        return pages + self.need() if began else pages

    def about(self):
        """What the pages Privacy and About show: the version, the folder and what is stored in it."""
        try: m = backends.chosen('text')
        except backends.EngineError: m = {}
        return dict(version=system.VERSION, folder=os.path.abspath('.'), model=dict(id=m.get('name') or 'No model chosen', revision='', bytes=m.get('size') or 0), packs=[], stored=[[g['label'], g['bytes']] for g in backup.removable()])

    def need(self):
        """A question waits for a model: begins the download when nothing speaks against it, and tells the page to look again. When only the connection, the disk
        or the memory is in the way, that is looked at again after a while."""
        if not any(not self.store.waits(room)['why'] for room, _ in self.store.waiting()): return []
        if not self.fetch.alone() and not self.look and self.fetch.may_change():
            def again():
                self.look = None
                return self.need()
            self.look = threading.Timer(download.AGAIN, lambda: self.later(again))
            self.look.daemon = True
            self.look.start()
        return [dict(autoChanged=1)]

    def waiting(self):
        """After everything that happens: a question that waits is asked as soon as a model can answer it, but not while the PC goes to sleep. And the built-in engine may have a look."""
        self.engine.look()
        return [] if self.gone or self.asleep or self.fetch.testing else self.answers.waiting()

    def data(self, x):
        """Backup, restore and removal (backup.py). Nothing changes before the person has said yes to what was shown."""
        action = x['action']
        if action == 'removeInfo': return [dict(removeInfo=backup.removable())]
        if action == 'backupStop':
            if self.work: self.work.stop = True
            return []   # the end of the work says it
        if self.work: return [] if action == 'restoreCancel' else [dict(notice='A backup is being made or checked. Wait until it is finished, or cancel it.')]
        if action == 'backupMake':
            self.keep()
            ready = backup.begin(self.store.db, system.VERSION + ' for Windows')
            return self.start(True, lambda step: dict(stay='data', notice=backup.make(ready, x['path'], step)))
        about, self.unpacked = self.unpacked, None
        if action == 'removeConfirm':
            if {'chats', 'models'} & set(x['groups']): return self.change(lambda: backup.remove(x['groups']))
            backup.remove(x['groups'])   # nothing of this is open
            return [dict(stay='data', notice=backup.resume())]
        if action == 'backupRestore':
            return self.start(False, lambda step: dict(restoreCheck=backup.unpack(x['path'], self.path, step)))
        if action == 'restoreConfirm' and about: return self.change(lambda: backup.restore(about))
        backup.drop()
        return [] if action == 'restoreCancel' else [dict(notice='That backup is not ready any more. Choose it again.')]

    def start(self, making, do):
        """Begins work on a backup. The page shows how far it is (host/adapter.js) and can go on meanwhile."""
        def end(page):
            self.work = None
            if 'restoreCheck' in page: self.unpacked = page['restoreCheck']
            return [dict(working=None), dict(backupBusy=False), page]
        self.work = backup.Work(making, do, lambda do: self.later(do), end)
        return [dict(backupBusy=True), *self.work.page()]

    def change(self, agreed):
        """The one place where the store is closed and opened again. `agreed` writes down what the person said yes to; open() does it."""
        try:
            self.close()   # also ends an answer: then no model is open, and the rights of its file are as before
            wrong = None
            try: agreed()
            except (OSError, places.Refused) as e: wrong = str(e) if isinstance(e, places.Refused) else 'That could not be begun. Check free space and try again. Your data is as it was before.'
            self.open()
            self.told = self.told or wrong
        except (OSError, sqlite3.Error, backup.CutOff) as e: raise Unopened from e
        self.gone = True
        return [dict(reopen=True)]   # host/adapter.js loads the page again

    def whole(self, text, column, id=None):
        """A question or an answer that the page sends back. It may have got only the beginning."""
        if not text or not door.NOTICE.search(text): return text
        whole = door.whole(text, self.answers.patch(self.store.rows()), column, id)
        return whole if column == 2 else whole[:12000]   # as answers.ask() takes it

    def votes(self, packet):
        if 'rows' in packet: packet['rows'] = self.answers.patch(packet['rows']); packet['rows'], packet['votes'] = door.shown(packet), self.store.feedback(packet['current'])
        if 'rows' in packet: packet['route'] = routes.view(self.store.db, packet['current'], self.answers.models())
        return packet

    def urgent(self, pages):
        """Where nobody answers yet, at a text that goes back to the message box or a question that waits, the page says where help is, as the Mac app does."""
        for p in pages:
            if 'keep' in p and danger.danger(p['keep']): p['help'] = True
            if p.get('waits') and danger.danger(p['waits'].get('q')): p['waits'] = dict(p['waits'], urgent=True)
        return pages

    def refuse(self, x):
        """An honest answer to a button whose feature is not here yet. What the person typed stays with them."""
        action = x['action']
        if x.get('op') == 'view' and action == 'tools' and contract.whole(x.get('id')): return [{'dev': {'id': x['id'], 'ok': NO_TOOLS}}]
        if action in RPC: return [{'dev': {'id': x['id'], 'error': system.NOT_YET}}] if contract.whole(x.get('id')) else []
        return [dict(notice=system.NOT_YET)]

    def models(self, x):
        """The one model a person can have so far, downloaded or by its file, and the check of any model file. Only the host names a file. After a check the
        page can ask for the same one again."""
        op = MODEL.get(x['action']) or x['op']
        if op in CATALOGUE: return self.catalogue(op, x) if contract.whole(x.get('id')) else []
        if op in PROGRAMS + CLOUD: return self.program(op, x) if contract.whole(x.get('id')) else []
        try:
            try: total = hardware.memory()['total']
            except (OSError, AttributeError): total = None
            if op in ('import', 'doctor'):
                path = x['path'] if x['action'] in MODEL else self.checked
                if not path: raise backends.EngineError('Choose the model file once more.')
            if op == 'doctor':
                self.checked = path
                self.report = doctor.inspect(path, total, memory.free()[0], shutil.disk_usage('.').free)
                v = dict(doctor=self.report)
            elif op == 'doctorSave':
                if not self.report: raise backends.EngineError('Check a model file first.')
                doctor.save(self.report, x['path'])
                v = dict(notice='Saved the report. It is sent nowhere; you decide who gets it.')
            elif op == 'fit': v = self.fits(x)
            elif op == 'routes': v = routes.table(self.store.db, self.answers.models())
            elif op == 'route':
                if bad := routes.choose(self.store.db, self.answers.models(), x.get('scope'), x.get('task'), x.get('model')): raise backends.EngineError(bad)
                v = self.listed(total)
            else:
                more, mine = {}, bool(download.by_key(x.get('key')))
                if (op == 'remove' and mine or op == 'use') and self.answers.job: raise backends.EngineError('Wait until the current answer has finished.')
                if op == 'firstrun': more = dict(available=shutil.disk_usage('.').free, **self.fetch.choices())
                elif op == 'use': self.fetch.use(download.by_key(x.get('key')) or self.fetch.about())
                elif op == 'autooff': self.fetch.act('cancel', x)
                elif op in FETCH: more = self.fetch.act(op, x)
                elif op == 'remove' and mine:   # deleting waits until the model has let go of its file
                    self.fetch.act(op, x)
                    self.fetch.remove(download.by_key(x['key']), lambda wrong='': [{'dev': dict(id=x['id'], error=wrong) if wrong else dict(id=x['id'], ok=self.listed(total))}])
                    return []
                if op == 'import':
                    if bad := doctor.blocker(path): raise backends.EngineError(bad)
                    backends.choose(path)
                elif op == 'remove': backends.forget()
                if op in ('import', 'remove', 'use'): self.answers.loaded.drop()
                v = self.listed(total) | more
                if op == 'import': v |= dict(notice='This model answers from now on.', doctor=None)   # the report has done its work
            return [{'dev': {'id': x['id'], 'ok': v}}] if contract.whole(x.get('id')) else []
        except (backends.EngineError, places.Refused, download.Problem) as e: return [{'dev': {'id': x['id'], 'error': str(e)}}] if contract.whole(x.get('id')) else []

    def listed(self, total=None):
        v = self.fetch.listing(backends.listing(total)) | cloud.state(self.store.prefs)
        return v | dict(route=routes.view(self.store.db, self.store.current, v))

    def record(self, key):
        """What is needed to load a model of the list that is not the usual one. That is the downloaded one: a file that somebody picked is only there as the usual one."""
        if not (m := download.by_key(key)): raise backends.EngineError('That model is not ready on this PC.')
        return dict(runtime='llama-cpu', path=places.usual(backends.model(os.path.abspath(download.file(m)))), name=m['name'])

    def catalogue(self, op, x):
        """Only this goes online, and only after the person has opened the catalogue. It does so on a thread of its own, so that chats never wait for it."""
        def answer(**more): return [{'dev': dict(id=x['id'], **more)}]
        if op == 'recommend': return answer(ok=dict(recommended=[hub.recommended()]))
        if op == 'source': return answer(error=f'Open this address in your browser: huggingface.co/{x["repo"]}' if hub.named(x.get('repo')) else 'That is not the name of a model on Hugging Face.')
        def run():
            try:
                if op == 'search': page = answer(ok=hub.search(x.get('text') or '', x.get('kind'), x.get('sort'), x.get('page')))
                else: page = answer(ok=hub.details(x.get('repo'), shutil.disk_usage('.').free))
            except hub.HubError as e: page = answer(error=str(e))
            except Exception as e:   # what they sent was odd in a new way
                print('catalogue:', type(e).__name__, file=sys.stderr, flush=True)
                page = answer(error=hub.UNREAD)
            finally: self.asking.release()
            self.later(lambda: page)
        if not self.asking.acquire(blocking=False): return answer(error='Hugging Face has not answered yet. Try again in a moment.')
        threading.Thread(target=run, daemon=True).start()
        return []

    def program(self, op, x):
        """What the page asks about Ollama and LM Studio (servers.py), and about cloud models (cloud.py). They are asked on a thread of its own; what follows from their answer is done here."""
        kind, busy = x.get('kind'), 'An answer is still being written. Wait for it or stop it, then try again.'
        def answer(do):
            try: return [{'dev': dict(id=x['id'], ok=do())}]
            except (servers.Trouble, backends.EngineError) as e: why = str(e)
            except OSError as e: print('program:', type(e).__name__, file=sys.stderr, flush=True); why = 'This could not be saved. The disk may be full.'
            return [{'dev': dict(id=x['id'], error=why)}]
        def use(entry):
            if self.answers.job: raise servers.Trouble(busy)
            if bad := backends.fault(entry): raise servers.Trouble(bad)   # it was disconnected meanwhile
            backends.write(entry)
            self.answers.loaded.drop()
            return self.listed()
        def forget():
            if self.answers.job: raise servers.Trouble(busy)
            servers.kind_of(kind)
            try: used = backends.chosen()['runtime'] == kind
            except backends.EngineError: used = False
            if used: backends.forget()
            servers.forget(kind)
            return self.listed() | dict(notice='That program was answering. No model is chosen now: pick another before sending a message.' if used else None)
        def consent():
            self.store.setting(cloud.CONSENT, '1' if x.get('on') is True else '0')
            if x.get('on') is not True: self.answers.withdrawn()
            return self.listed()
        def account(found):
            text, name = found
            cloud.keep(text)
            if not text:   # the yes went with it: a token that is added later is asked about again
                self.store.setting(cloud.CONSENT, '0')
                self.answers.withdrawn()
            return self.listed() | dict(user=name or None)
        def far():
            if not cloud.token(): raise cloud.Trouble('Add your Hugging Face token first.')
            if self.store.prefs.get(cloud.CONSENT) != '1': raise cloud.Trouble('Confirm how cloud answers work first.')
            entry = cloud.record(x.get('model'))
            if cloud.unnamed(entry): raise cloud.Trouble('Choose which company runs this model. The text would go there.')
            return use(entry)
        now = dict(serverforget=forget, consent=consent, usecloud=far)
        if op == 'token' and not str(x.get('token') or '').strip(): now['token'] = lambda: account(('', ''))
        if op in now: return answer(now[op])
        ask, then = {'token': (lambda: cloud.tried(x.get('token')), account), 'cloudmodels': (lambda: cloud.hosted(x.get('text')), lambda v: v), 'cloudproviders': (lambda: cloud.providers(x.get('model')), lambda v: v),
                     'serverconnect': (lambda: servers.connect(kind, x.get('address'), x.get('token')), servers.keep), 'servermodels': (lambda: servers.models(kind), lambda v: v),
                     'useserver': (lambda: servers.choose(kind, x.get('model')), use)}[op]
        def run():
            try: v = ask(); page = lambda: answer(lambda: then(v))
            except Exception as e:
                why = str(e) if isinstance(e, servers.Trouble) else 'The answer of the other program could not be read.'
                if not isinstance(e, servers.Trouble): print('program:', type(e).__name__, file=sys.stderr, flush=True)
                page = lambda: [{'dev': dict(id=x['id'], error=why)}]
            finally: self.calling.release()
            self.later(page)
        if not self.calling.acquire(blocking=False): return [{'dev': dict(id=x['id'], error='The other program has not answered yet. Try again in a moment.')}]
        threading.Thread(target=run, daemon=True).start()
        return []

    def fits(self, x):
        """What the chosen model needs and what is free, for the page."""
        room, _ = memory.free()
        if room is None: raise backends.EngineError('Windows does not say how much memory is free.')
        try: m = memory.look(backends.chosen('text')['path'])
        except (backends.EngineError, KeyError): m = None   # no model, or one in another program
        context = x['context'] if contract.whole(x.get('context')) else memory.CONTEXT
        room += self.answers.loaded.holds()   # what the loaded model has is not free, but there for a model
        return dict(fits={v['key']: memory.fit(m, context, room) for v in [self.listed()['active']]} if m else {}, room=room, link=dict(on=False, used=False), preferred='')

    def failed(self, x, e):
        """An error in one action must not end the service. Only the kind and place of the error are logged, never chat text."""
        self.store.db.rollback(); self.engine.failed(x, e)
        place = traceback.extract_tb(e.__traceback__)[-1]
        print(f'{x["action"]}: {type(e).__name__} at {pathlib.Path(place.filename).name}:{place.lineno}', file=sys.stderr, flush=True)
        if spare.lost(e) and not spare.sound(spare.FILE): text = self.hurt()
        else: text = system.explain(e, self.store.diskfull(e))
        if x['action'] == 'ask': pages = self.answers.back(x, text + ' Your message was not sent.'); return pages + self.keeper.answer(x, pages)
        if x['action'] in (*MODEL, 'models') and contract.whole(x.get('id')): return [{'dev': {'id': x['id'], 'error': text}}]
        return [dict(promptResult=x.get('request'), promptError=text) if x['action'] == 'promptSave' else dict(notice=text)]

    def hurt(self):
        """A part of the history cannot be read, which can come out long after the start. The next start goes back to the copy, if that is whole."""
        return system.HURT + (system.AGAIN if spare.sound(spare.SPARE) else '')

    def keep(self, back=False):
        """Saves what was typed, so that a crash does not take it along. A temporary chat is never written; `back`: the page wants its words again, so there is a mark for them."""
        self.fresh = False
        with self.store.db as db:
            for room, text in self.typed.items():
                if not self.answers.temporary(room): db.execute('update rooms set draft=? where id=?', (text, room))
                elif back: db.execute('update rooms set draft=? where id=?', (self.words.hide(text), room))
        self.typed.clear()

    def close(self):
        db = self.store.db
        try:
            if self.look: self.look.cancel()
            if self.woken: self.woken.cancel()
            if self.asleep: self.asleep.cancel()
            self.look = self.asleep = self.woken = None
            if self.work: backup.leave(self.work)
            self.fetch.close()
            self.linked.close()
            self.scenes.close()
            self.comp.close()
            self.rest.close()
            self.meter.close()
            self.desk.close()
            self.answers.close()
            self.chat.close()
            self.keeper.close()
            self.engine.close()   # after them, because it hears how they ended
            self.builtin.close()   # its files are not held any more, and no check of them goes on
            self.shelf.close()   # after the answers, which may be looking something up
            self.keep()
            self.store.current = -1
            self.store.drop_temporary()
            db.commit()
            spare.save(db)
        finally:
            db.close()
            self.book.close()


def serve(service, source, out):
    """One answer per request, in order. A thread of its own reads, so a request can be cancelled while it waits or runs. In between, steps of
    a model's answer go to the page without a request."""
    limit, todo, lock = contract.LIMITS['line_bytes'], queue.SimpleQueue(), threading.Lock()
    waiting, cancelled, running = {}, set(), None   # under the lock: numbers with their action, those to drop, the one at work

    def read():
        """A line that is too long is skipped to its end, so the next one is read from its start."""
        last = 0
        try:
            while raw := source.readline(limit + 2):
                if not raw.endswith(b'\n'):
                    if len(raw) < limit + 2: break   # the host is gone in the middle of a line
                    while (rest := source.readline(limit)) and not rest.endswith(b'\n'): pass
                try: id, x = contract.request(raw.rstrip(b'\r\n'), last)
                except contract.Fault as e:
                    last = max(last, e.id or 0)
                    todo.put((e.id, e))
                    continue
                last = max(last, id)
                with lock:
                    if x is not None: waiting[id] = x['action']
                    elif waiting.get(id) in contract.RULES['latest']:
                        cancelled.add(id)
                        if running == id: service.store.db.interrupt()
                if x is not None: todo.put((id, x))
        except OSError: pass
        finally: todo.put(None)

    def say(raw):
        out.write(raw + b'\n')
        out.flush()
    def told(pages):
        """Sends on what is too large for one line, a scene with its pictures or a project with its files, and returns the rest."""
        parts, rest = scenewin.split(service.words.show(service.urgent(pages)))
        for p in parts: say(contract.line(type='step', pages=[p]))
        return [service.engine.noticed(p) for p in rest]
    def step(do):
        """An error here must not end the service either."""
        try: pages = [service.votes(p) for p in [*do(), *service.waiting()]]
        except Exception as e: pages = service.failed(dict(action='step'), e)
        try: send(told(pages))
        except UNSAYABLE as e: send(service.failed(dict(action='step'), e))
    def send(pages):
        """Pages without a request. When they are too much for one line, each goes by itself, so that only the one that is too large is missing."""
        if not pages: return
        raw = contract.told(type='step', pages=pages)
        if len(raw) <= contract.LIMITS['answer_bytes']: say(raw)
        elif len(pages) > 1:
            for p in pages: send([p])
        else: say(contract.line(type='step', pages=[dict(notice='That is too large to show at once.')]))
    service.later = lambda do: todo.put((None, do))
    say(contract.line(type='ready', python=platform.python_version()))
    threading.Thread(target=read, daemon=True).start()
    def following():
        """The next request. When nothing comes for a second after typing, the typed text is saved, and so is an answer that could not be saved before."""
        while True:
            try: return todo.get(timeout=1 if service.fresh or service.answers.unsaved else None)
            except queue.Empty:
                step(lambda: service.answers.save(first=False))
                try: service.keep()
                except sqlite3.Error as e: print('typed text:', type(e).__name__, file=sys.stderr, flush=True); service.engine.care.typed(e)   # tried again after more typing, and at the end

    while item := following():
        id, x = item
        if callable(x):
            step(x)
            continue
        if isinstance(x, contract.Fault):
            say(contract.line(type='fault', id=id, code=x.code))
            continue
        with lock: running, drop = id, id in cancelled
        pages, error = [], None
        if not drop:
            try:
                pages = service.act(x)
                try: pages = pages + [service.votes(p) for p in [*service.answers.after(x['action']), *([] if x['action'] in READING else service.chat.swept()), *service.waiting()]]
                except Exception as e: pages = pages + service.failed(dict(action='step'), e)   # the reply itself is right, and without it the window might not even open
            except Exception as e: error = e
        with lock:
            running, drop = None, id in cancelled
            cancelled.discard(id)
            del waiting[id]
        if drop:
            say(contract.line(type='fault', id=id, code='cancelled'))
            continue
        if error: pages = service.failed(x, error)
        try: raw = contract.told(type='reply', id=id, pages=told(pages))
        except UNSAYABLE as e:
            service.failed(x, e)   # for the log
            raw = contract.line(type='fault', id=id, code='failed')
        say(raw if len(raw) <= contract.LIMITS['answer_bytes'] else contract.line(type='fault', id=id, code='too_large'))


def main(store):
    system.quiet()
    source, out = sys.stdin.buffer, sys.stdout.buffer
    sys.stdout = sys.stderr   # a stray print can never become part of an answer
    def unopened(e):
        print('store:', type(e).__name__, file=sys.stderr, flush=True)
        out.write(contract.line(type='fault', id=None, code='restore' if isinstance(e, backup.CutOff) else 'store') + b'\n')
        out.flush()
        return 1
    try: service = Service(store)
    except (OSError, sqlite3.Error, backup.CutOff) as e: return unopened(e)
    gone = False
    try: serve(service, source, out)
    except Unopened as e:
        unopened(e.__cause__)
        os._exit(1)   # as below
    except OSError: gone = True   # nobody hears the answers any more
    except BaseException:
        service.close()
        raise
    service.close()
    if gone: os._exit(0)          # the reading thread may still wait, and Python would wait for it
    return 0


if __name__ == '__main__': sys.exit(main(sys.argv[1]))
