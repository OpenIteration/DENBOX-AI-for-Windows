"""Linked Artifacts (Make something). upstream/linked.py does the work, as in the Mac app; this brings it the text of the files and the replies of a model.

It keeps what Windows keeps apart: files are read by the reader in its container, only the model that runs inside DENBOX AI is asked, one thing at a time with the
answers, and a document is written only where the person chose in a window of Windows. linked.py gets text, never a path. The Mac's linkedworker.py is not used."""
import pathlib, runpy, sqlite3, sys, threading, types

import answers, backends, contract, engine, files, memory, places, routes

BUSY = 'The model is busy. Wait until it has finished, or stop it.'


def said(e): print('project:', type(e).__name__, file=sys.stderr, flush=True)   # only the kind: never a text or a name


def refused(why): return {'linked': {'error': {'kind': 'refused', 'message': why}}}


def idle(): return {'linked': {'busy': None}}


def whole(name, found):
    """The text of a file for a project. A file of which only a part was read is refused: a cost that was left out would be missing from every sum."""
    if found.total > len(found.pages) or any(p.missing for p in found.pages) or {'rows', 'formulas'} & set(found.notes):
        raise files.Refused(f'“{name}” could not be read whole, so nothing was made from it. ' + ' '.join(found.gaps()))
    if not found.unit: return found.text()
    return '\n'.join(p.text for p in found.pages if p.text.strip())   # without the "Page 1: " that Found.text() puts there for a model: it would become the title


class Task:
    """What stands in answers.job while the model reads the files of a new project: no other answer begins, and Stop, sleep and the end reach it."""
    turn, temp, yes, stop = 0, False, None, answers.Job.stop

    def __init__(self, linked, mine, made, path, context):
        self.linked, self.mine, self.made, self.room, self.path, self.context = linked, mine, made, mine['room'], path, context
        self.model, self.reader, self.stopped, self.over = answers.guard.Model(path, context), mine['reader'], False, threading.Event()
        self.outputs, self.why = {}, ''


class Linked:
    def __init__(self, store, later, desk, answers_, code):
        """`code`: the path of linked.py."""
        self.store, self.later, self.desk, self.answers, self.code = store, later, desk, answers_, pathlib.Path(code)
        self.shared, self.mine, self.closed = None, None, False   # `mine`: the project that is being started
        self.readers = set()   # those that read a newer file for a source

    def mac(self):
        if not self.shared:
            shared = runpy.run_path(str(self.code))
            shared['failed'].__globals__['traceback'] = types.SimpleNamespace(print_exception=said)   # a traceback could hold text of a file
            self.shared = shared
        return self.shared

    def act(self, x):
        """One checked request; returns what the page is to receive."""
        action, room, project, base = x['action'], self.store.current, x.get('id'), x.get('base')
        mac = self.mac()
        try:
            if action == 'linked':
                if x['op'] == 'start': return self.start(room, x.get('data'))
                if x['op'] == 'stop': return self.stop()
                return mac['handle'](self.store.db, room, x['op'], x.get('data'), base, project)
            mac['check'](self.store.db, room, project, base)
            if action == 'linkedSave':
                _, raw = mac['export_bytes'](self.store.db, project, x['format'])
                try: places.write(x['path'], raw, picked=True)
                except places.Refused as e: return [refused(str(e))]
                except OSError: return [refused('Could not save the file. Check free space and choose a writable folder.')]
                return [dict(notice='Saved')]
            return self.replace(room, project, base, x['key'], x['path'])
        except Exception as e: return mac['failed'](self.store.db, room, project, e)

    # ---- the files

    def aside(self, work, then):
        """`work` reads on a thread of its own; then(its result, why it failed) follows on the first thread."""
        def run():
            made, why = None, ''
            try: made = work()
            except ValueError as e: why = str(e)   # also files.Refused: written for the person
            except engine.Stopped: why = 'Reading the files was stopped.'
            except Exception as e:
                said(e)
                why = 'These files could not be read.'
            self.later(lambda: [] if self.closed else then(made, why))
        threading.Thread(target=run, daemon=True).start()

    def replace(self, room, project, base, key, path):
        """A newer file in place of a source. No copy of it is kept, only its text."""
        reader = files.Reader()
        self.readers.add(reader)
        def read():
            try:
                name, raw = files.taken(path)
                ext = files.fits(name, len(raw))
                return dict(name=name, ext=ext, text=whole(name, reader.read(raw, ext)), sha256=files.hashlib.sha256(raw).hexdigest())
            finally: self.readers.discard(reader)
        def done(file, why):
            if self.store.current != room: return []
            if why: return [refused(why)]
            try: return self.mac()['replace_source'](self.store.db, room, project, base, key, file)
            except Exception as e: return self.mac()['failed'](self.store.db, room, project, e)
        self.aside(read, done)
        return []

    def start(self, room, data):
        mac, db = self.mac(), self.store.db
        request, ids = mac['request_of'](data)
        if self.mine or getattr(self.answers.job, 'linked', None): return [refused('A project is being made already.')]
        temp, project = db.execute('select temp,project from rooms where id=?', (room,)).fetchone()
        if str(project).startswith('Case: '): return [refused('This is not available in a legal case.')]
        if temp: return [refused('A temporary chat cannot hold a project.')]
        cards = {c['id']: c for c in self.store.staged(room)}
        if any(i not in cards for i in ids): return [refused('An attachment is no longer there. Check the files and try again.')]
        if self.answers.job and self.model(room): return [refused(BUSY)]
        mine = self.mine = dict(room=room, cards=[cards[i] for i in ids], reader=files.Reader())
        def read():
            got = []
            for c in mine['cards']:
                found = self.desk.again(c, files.DRAFTS, mine['reader'])
                got.append(dict(name=c['name'], ext=files.fits(c['file'], 1), text=whole(c['name'], found), sha256=c['sha256']))
            return mac['begin'](got, request)
        self.aside(read, lambda made, why: self.ask(mine, made, why))
        return [{'linked': {'busy': 'Reading your files'}}]

    # ---- the model

    def model(self, room):
        """The entry of the model that reads the files of a new project: only one that runs inside DENBOX AI, or None."""
        v = self.answers.models()
        way = routes.decide(self.store.db, room, v)
        if way['why']: return None
        try: entry = backends.chosen('text') if way['key'] == (v['active'] or {}).get('key', '') else self.answers.record(way['key'])
        except backends.EngineError: return None
        return entry if 'path' in entry else None

    def ask(self, mine, made, why):
        """The files are read. Without a model inside DENBOX AI the project is made at once, and the form asks for what is missing."""
        if self.mine is not mine: return []   # stopped
        try:
            if why:
                self.mine = None
                return [idle(), refused(why)]
            entry = self.model(mine['room'])
            if not entry: return self.make(mine, made, {})
            if self.answers.job:
                self.mine = None
                return [idle(), refused(BUSY)]
            loaded = self.answers.loaded
            context, short = memory.plan(memory.look(entry['path']), loaded.holds())
            if loaded.ready(entry['path']) and loaded.context > context: context, short = loaded.context, ''
            if not context: return self.make(mine, made, {}, short)
            task = self.answers.job = Task(self, mine, made, entry['path'], context)
            loaded.do(lambda: self.run(task))
            return [{'linked': {'busy': 'Waiting for the model'}}]
        except Exception as e:
            said(e)
            self.mine = None
            return [idle(), refused('The project could not be made.')]

    def run(self, task):
        """On the thread of the model."""
        status = lambda text: self.later(lambda: [{'linked': {'busy': text.rstrip('…')}}] if self.mine is task.mine else [])
        loaded = self.answers.loaded
        try:
            task.model, _ = loaded.get(task.path, task.context, status, task.model)
            status('Reading your files')
            for p in task.made['prompts']:
                if task.stopped: raise engine.Stopped()
                out = ''
                try:
                    for step in task.model.stream([dict(role='user', content=p['text'])], p['limit'], False):
                        if not step.thought: out += step.text
                except engine.TooLong as e:   # the other question may still fit
                    task.why = str(e)
                    continue
                task.outputs[p['name']] = contract.mended(out).rpartition('</think>')[2].replace('<|im_end|>', '').strip()
        except engine.Stopped: task.stopped = True
        except Exception as e:
            task.why = str(e) if isinstance(e, engine.EngineError) else 'The model could not be used.'
            if not isinstance(e, engine.EngineError): said(e)
            loaded.unload()
        task.over.set()
        if task.model is loaded.model and not task.model.alive(): loaded.unload()
        self.later(lambda: self.ended(task))

    def ended(self, task):
        if self.closed or self.answers.job is not task: return []
        self.answers.job = None
        if self.mine is not task.mine: return [] if self.mine else [idle()]   # stopped: nothing is made
        if task.stopped:   # nothing is made
            self.mine = None
            return [idle()]
        return self.make(task.mine, task.made, task.outputs, task.why)

    def make(self, mine, made, outputs, why=''):
        store, room = self.store, mine['room']
        self.mine = None
        if not store.db.execute('select 1 from rooms where id=?', (room,)).fetchone(): return [idle()]   # the chat was deleted meanwhile
        try: pages = self.mac()['finish'](store.db, room, made, outputs)
        except Exception as e:
            said(e)
            store.db.rollback()
            return [idle(), refused('The project could not be saved. ' + (store.FULL if store.diskfull(e) else 'Your files are still attached.'))]
        project = pages[0]['linked'].get('view')
        if project:   # the project has its own copy of the text, so the files leave the message box
            for c in mine['cards']:
                if card := store.unstage(c['id'], room): self.desk.drop(card)
            if not store.db.execute('select 1 from turns where room=?', (room,)).fetchone():
                with store.db as db: db.execute("update rooms set title=? where id=? and title in ('New chat','First conversation')", (project['title'], room))
        note = [dict(notice=('The model helped only in part. ' if outputs else 'The files were read without the model. ') + why)] if why else []
        if store.current != room: return [idle(), store.packet(), dict(notice='Your project is ready in its chat.' if project else pages[0]['linked']['error']['message'])]
        return [idle(), store.packet(), *pages, *note]

    def stop(self):
        mine, self.mine = self.mine, None
        if mine: mine['reader'].stop()
        task = self.answers.job
        if mine and getattr(task, 'mine', None) is mine: task.stop()
        return [idle()]

    def close(self):
        """Before the store is closed: what is still being read is stopped and comes to nothing."""
        self.closed = True
        if self.mine: self.mine['reader'].stop()
        for reader in list(self.readers): reader.stop()
        self.mine = None
