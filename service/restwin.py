"""“Do the rest” on Windows: one example, one question, one review, then copies under new names with an index. See docs/DO_THE_REST.md.

The work is that of the Mac app: rest_core.py (the rules), rest_files.py (the copies), rest.py (sentences, what was learned) and restdesk.py (one press at a time) are copies of its
files, byte for byte. This file gives them what is different here. The host opens the file windows, so no path comes from the page or from a model. The text of a file comes from the
reader in its container. A model that runs inside DENBOX AI is asked only for words that no file explains, and its answer is a suggestion. The host opens the finished index in another
program and reads that window; it takes nothing but an index that DENBOX wrote."""
import os, pathlib, queue, sys, threading, types

import answers, attach, compcontrol, contract, engine, files, linkedwin, memory, places, restdesk

APPS = [dict(name='Notepad', bundle='notepad'), dict(name='The usual program for tables', bundle='usual')]
NEEDS = ('choose', 'more', 'learn', 'show', 'make')   # not in a legal case
OPENED = 45   # seconds until the host has to have read the other window. It gives up long before
WHY = dict(gone='The program did not show the index in time. Nothing was compared.', refused='The index could not be opened. Windows may have no program for tables, or the file was changed.',
           barred='This program cannot be read here. Choose the other one.')


class Bell:
    """What answers.py stops when it stops this work. There is no file being read by then."""
    def stop(self): pass


class Task(linkedwin.Task):
    """What stands in answers.job while the model looks for an answer: no other one begins, and Stop, sleep and the end reach it."""
    def __init__(self, rest, room, path, context, prompts, done, status):
        super().__init__(rest, dict(room=room, reader=Bell()), dict(prompts=prompts), path, context)
        self.done, self.status = done, status


class Rest:
    def __init__(self, store, later, answers_, linked, comp):
        """`linked` and `comp`: the others who use the same model. `comp` also knows which model a task here may have."""
        self.store, self.later, self.answers, self.linked, self.comp, self.closed = store, later, answers_, linked, comp, False
        self.out, self.given, self.reader, self.asked, self.number = [], [], None, None, 0   # `out`: what the page is to receive after this step; `given`: the paths that the person has just picked; `asked`: (number, box) of the window the host is reading
        self.desk = restdesk.Desk('rest', types.SimpleNamespace(pick=self.pick, text=self.text, later=self.back, tell=lambda v: self.out.append(dict(rest=v)), model=self.model, ask=self.ask,
                                                                openfile=self.openfile, reveal=lambda p: self.out.append(dict(restShow=str(p))), say=lambda text: None))

    # ---- what the page and the host say, on the first thread

    def act(self, x):
        """One checked request; returns what the page is to receive."""
        action = x['action']
        if action == 'restSeen':   # from the host
            if self.asked and self.asked[0] == x['step']: self.asked[1].put(x); self.asked = None
            return []
        op, given = x.get('op') or '', []
        if action == 'restPick':
            if op not in ('choose', 'more', 'learn'): return [self.no(x, 'That was not understood.')]
            given = x['paths']
        elif action in ('restFolder', 'restRule'): op, given = ('place' if action == 'restFolder' else 'bring'), [x['path']]
        elif op in ('choose', 'more', 'learn', 'place', 'bring'): return [self.no(x, 'Choose the files in the window of Windows.')]   # only with a pick
        if op in NEEDS and self.comp.case(self.store.current): return [self.no(x, compcontrol.CASES)]
        a = {k: x[k] for k in ('text', 'n', 'name', 'rule', 'app', 'model') if x.get(k) is not None}
        if x.get('item') is not None: a['id'] = x['item']
        if op == 'make':
            self.desk.x.room = self.store.current   # the record says in which chat it was done
            keys, names = x.get('keys') or [], x.get('names') or []
            if len(keys) != len(names) or len(set(keys)) != len(keys): return [self.no(x, 'That was not understood.')]
            a['names'] = dict(zip(keys, names))
        try:
            self.given = [places.usual(places.allowed(p, picked=True)) for p in given]
            v = self.desk.do(op, a)
        except (restdesk.Bad, restdesk.Refused, places.Refused, ValueError) as e: return [*self.took(), self.no(x, str(e))]
        except OSError as e: return [*self.took(), self.no(x, restdesk.F._said(e))]
        finally: self.given = []
        if op == 'view': v = dict(v, apps=APPS, dictate=False, no=compcontrol.CASES if self.comp.case(self.store.current) else '')
        return [*self.took(), dict(dev=dict(id=x['id'], ok=v))]

    def no(self, x, why): return dict(dev=dict(id=x['id'], error=why))

    def took(self):
        out, self.out = self.out, []
        return out

    def back(self, do):
        """`do` on the first thread, and what it tells the page."""
        def run():
            if self.closed: return []
            do()
            return self.took()
        self.later(run)

    # ---- what the desk asks for

    def pick(self, kind): return self.given or None

    def text(self, path, going):
        """(the text of a file, what is missing of it), from the reader in its container. Not on the first thread."""
        going()
        name, raw = files.taken(path)
        reader = self.reader = files.Reader()
        if self.desk.stopped.is_set(): reader.stop()   # pressed in this very moment
        try: found = reader.read(raw, files.fits(name, len(raw)))
        except engine.Stopped: raise InterruptedError from None
        finally: self.reader = None
        text = found.text()
        if not text.strip(): raise ValueError(' '.join(found.gaps()) or 'No text could be read from it.')
        return text, ' '.join([*found.gaps(), found.seen()]).strip()

    def model(self, which=''):
        """The model that is asked when a file does not say what its values are, or why there is none."""
        m = self.comp.choice(which)
        return dict(key=m['key'], name=m['name'], why=m['why'].replace('DENBOX CompControl needs', 'This needs').replace('What is in your windows', 'What is in your files'))

    def ask(self, prompts, shown, done, status):
        """Asks exactly the model that was shown. Returns a way to stop it."""
        m = self.comp.choice('' if shown['key'] == self.comp.choice()['key'] else shown['key'])
        if m['why'] or m['key'] != shown['key'] or not m['entry']: raise ValueError('The model changed after it was shown. Try again to use the one that is shown now.')
        if self.answers.job or self.linked.mine or self.comp.task: raise ValueError(linkedwin.BUSY)
        loaded, path = self.answers.loaded, m['entry']['path']
        try: context, short = memory.plan(memory.look(path), loaded.holds())
        except OSError: raise ValueError('The file of this model is not where it was.') from None
        if loaded.ready(path) and loaded.context > context: context, short = loaded.context, ''
        if not context: raise ValueError(short)
        task = self.answers.job = Task(self, self.store.current, path, context, prompts, done, status)
        loaded.do(lambda: self.run(task))
        return task.stop

    def run(self, task):
        """On the thread of the model."""
        loaded = self.answers.loaded
        try:
            task.model, _ = loaded.get(task.path, task.context, lambda text: self.back(lambda: task.status(text.rstrip('…'))), task.model)
            self.back(lambda: task.status('The model on this PC is looking'))
            for p in task.made['prompts']:
                if task.stopped: raise engine.Stopped()
                out = ''
                if attach.tokens(p['text']) + p['limit'] > task.context: raise engine.TooLong('This is more than the model can read at once.')
                for step in task.model.stream([dict(role='user', content=p['text'])], p['limit'], False):
                    if task.stopped: raise engine.Stopped()
                    if not step.thought: out += step.text
                task.outputs[p['name']] = contract.mended(out).rpartition('</think>')[2].replace('<|im_end|>', '').strip()
        except engine.Stopped: task.stopped = True
        except Exception as e:
            task.outputs, task.why = {}, str(e) if isinstance(e, engine.EngineError) else 'The model could not be used.'
            if not isinstance(e, engine.EngineError): print('rest:', type(e).__name__, file=sys.stderr, flush=True)   # only the kind: never a text of a file
            if not isinstance(e, engine.TooLong): loaded.unload()
        task.over.set()
        if task.model is loaded.model and not task.model.alive(): loaded.unload()
        self.later(lambda: self.ended(task))

    def ended(self, task):
        if self.closed: return []
        if self.answers.job is task: self.answers.job = None
        task.done({} if task.stopped else task.outputs, 'It was stopped.' if task.stopped else task.why)   # after Stop the desk drops what comes late by itself
        return self.took()

    def openfile(self, path, app, stop):
        """The host opens the index and reads the window that shows it. Not on the first thread. (the name of the program, what its window says)"""
        if app not in [a['bundle'] for a in APPS]: raise ValueError('Choose the program for the index.')
        box = queue.SimpleQueue()
        self.number += 1
        number = self.number
        def begin():
            self.asked = (number, box)
            self.out.append(dict(restOpen=dict(step=number, path=str(path), app=app)))
        self.back(begin)
        for _ in range(OPENED * 5):
            if stop.wait(.2): raise ValueError('You stopped it.')
            if not box.empty(): break
        else: raise ValueError(WHY['gone'])
        x = box.get()
        if x['state'] != 'read': raise ValueError(WHY.get(x['state'], WHY['gone']))
        return x.get('app') or 'The program', x.get('text') or ''

    # ---- the end

    def stop(self):
        """The page is new, or the PC goes to sleep: what only reads ends. Copies that are being made are finished, for each file of them is whole."""
        if self.desk.busy and not self.desk.busy.get('copying'): self.desk.stop()
        if reader := self.reader: reader.stop()

    def close(self):
        """Before the store is closed. A batch in the middle of its copies ends after the file at hand, and its record says how to go on."""
        self.closed = True
        self.desk.stop()
        self.stop()
