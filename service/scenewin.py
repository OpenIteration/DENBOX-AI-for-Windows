"""The 3D workspace. upstream/scene_store.py does the work, as in the Mac app: it checks a scene and keeps it in the history. This brings it what Windows does in its own way.

A file is only read or written where the person chose in a window of Windows, and Python looks at no more of it than its first bytes: the page reads it (scene/codec.mjs).
Only the model that runs inside DENBOX AI is asked, one thing at a time with the answers. What it says is text for the page, which checks it (parseEdits); nothing of it is run.

One message holds 1 MB (contracts/bridge.json), and a scene with pictures, or a film as single frames, is larger. So both ways it goes in parts, which host/adapter.js makes and
puts together: up as scenePart with Base64, each asked for by the answer to the one before; down as steps with parts of the text."""
import base64, itertools, json, os, pathlib, runpy, threading, types

import answers, contract, engine, files, linkedwin, memory, places

BUSY = linkedwin.BUSY
NONE = 'No model that runs inside DENBOX AI can be used in this chat now. You can change everything with the controls beside the scene.'
MISSING = 'The 3D workspace is not part of this copy of DENBOX AI.'
BROKEN = 'This did not arrive whole. Nothing was saved. Try again.'
REPLY = 1500       # tokens for the changes, as on the Mac
SAID = 100_000     # characters of a reply that the page gets
PIECE = 2_000_000  # characters of a large answer in one line. In a line they can double, and it still holds (answer_bytes)
HALF = 3           # how many large messages may lie here unfinished: one that is on its way, and one whose file window is open
number = itertools.count(1)


def split(pages):
    """(parts, the other pages). A page about a scene, or about a project with the text of its files, that is too large for one line becomes parts of its text, which host/adapter.js joins again."""
    parts, rest = [], []
    for p in pages:
        text = json.dumps(p, separators=(',', ':'), allow_nan=False) if 'scene' in p or 'linked' in p else ''
        if len(text) <= PIECE:
            rest.append(p)
            continue
        key = next(number)
        parts += [dict(scenePart=dict(key=key, at=at, data=text[at:at + PIECE], last=at + PIECE >= len(text))) for at in range(0, len(text), PIECE)]
    return parts, rest


def idle(): return {'scene': {'busy': None}}


class Task(linkedwin.Task):
    """What stands in answers.job while the model works on a change of a scene. `linked` is the name by which answers.py finds who ends it."""
    def __init__(self, scenes, room, scene, text, path, context):
        super().__init__(scenes, dict(room=room, reader=files.Reader()), None, path, context)
        self.scene, self.text, self.reply = scene, text, ''


class Scenes:
    def __init__(self, store, later, answers_, linked, code):
        """`linked`: linkedwin.Linked, which knows the model for such work. `code`: the path of scene_store.py."""
        self.store, self.later, self.answers, self.linked, self.code = store, later, answers_, linked, pathlib.Path(code)
        self.shared, self.asking, self.closed = None, None, False
        self.parts = {}   # large messages on their way: {number: (the chat they were sent in, [Base64, ...] or why it was refused)}

    def mac(self):
        if not self.shared:
            if not self.code.exists(): raise ValueError(MISSING)
            shared = runpy.run_path(str(self.code))
            shared['failed'].__globals__['traceback'] = types.SimpleNamespace(print_exception=linkedwin.said)   # a traceback could hold text of a scene
            self.shared = shared
        return self.shared

    def failed(self, room, scene, e, op):
        if not self.shared: return [{'scene': {'error': {'kind': 'refused', 'message': str(e) if isinstance(e, ValueError) else 'This could not be done.', 'op': op}}}]
        return self.shared['failed'](self.store.db, room, scene, e, op)

    def act(self, x):
        """One checked request; returns what the page is to receive."""
        action, room, scene = x['action'], self.store.current, x.get('id')
        if action == 'scenePart': return self.part(x)
        op = x['op'] if action == 'scene' else action
        try:
            if op == 'stop': return self.stop()
            data = x.get('data')
            if x.get('part') is not None:
                if data is not None: raise ValueError(BROKEN)
                room = self.parts.get(x['part'], (room,))[0]   # another chat can have been opened while the parts were on their way
                data = self.whole(x['part'], op != 'sceneSave')
            mac = self.mac()
            if op == 'sceneImport': return self.bring(room, scene, x['path'])
            if op == 'sceneSave': return self.away(room, self.save(room, scene, x['format'], data, x['path']))
            if op in ('ask', 'create') and self.case(room): raise ValueError('This is not available in a legal case.')
            if op == 'ask': return self.ask(room, scene, mac['ask_of'](data))
            return self.away(room, mac['handle'](self.store.db, room, op, data, x.get('base'), scene))
        except Exception as e: return self.away(room, self.failed(room, scene, e, op))

    def away(self, room, pages):
        """The page shows another chat by now and waits for nothing of this one. A view would open there, so only what went wrong is told."""
        if room == self.store.current: return pages
        return [dict(notice='The 3D scene of the chat before was not saved. ' + p['scene']['error']['message']) for p in pages if 'error' in p['scene']]

    def case(self, room): return str(self.store.db.execute('select project from rooms where id=?', (room,)).fetchone()[0]).startswith('Case: ')

    # ---- a large message in parts

    def part(self, x):
        """Every part gets an answer, and only then host/adapter.js sends the next one. When something is wrong with one, the message itself comes at once and is told why."""
        n, data = x['part'], x['data']
        if x['at'] == 0:
            self.parts.pop(n, None)
            while len(self.parts) >= HALF: del self.parts[next(iter(self.parts))]   # the oldest one: its file window was closed, or the page was loaded again
            self.parts[n] = self.store.current, []
        room, have = self.parts.get(n, (0, None))
        if isinstance(have, list):
            size = sum(map(len, have))
            try:
                if size // 4 * 3 != x['at'] or not x['last'] and '=' in data: raise ValueError
                base64.b64decode(data, validate=True)
                most = self.mac()['FILE']
                if (size + len(data)) // 4 * 3 > most + 3: self.parts[n] = room, 'This is larger than %d MB. Choose a smaller size or a shorter interval.' % (most >> 20)
                else: have.append(data)
            except ValueError as e: self.parts[n] = room, MISSING if str(e) == MISSING else BROKEN
        return [dict(scenePart=dict(part=n, whole=n in self.parts and isinstance(self.parts[n][1], list)))]

    def whole(self, n, text):
        """What has arrived under this number: as Base64, or the text that it stands for."""
        _, have = self.parts.pop(n, (0, None))
        if not isinstance(have, list) or not have: raise ValueError(have or BROKEN)
        have = ''.join(have)
        if not text: return have
        try: return base64.b64decode(have, validate=True).decode('utf-8')
        except ValueError: raise ValueError(BROKEN) from None

    # ---- the files

    def save(self, room, scene, format, data, path):
        """A picture, a model, the frames or the scene itself, at the place that the person chose. The window has shown the place, so the suggested name is not needed."""
        _, raw = self.mac()['export_bytes'](self.store.db, room, scene, format, data)
        try: places.write(path, raw, picked=True)
        except OSError: raise ValueError('Could not save the file. Check free space and choose a writable folder.') from None   # places.Refused is a ValueError with its own words
        return [{'scene': {'saved': {'id': scene, 'format': format, 'file': files.clean(path)}}}]

    def bring(self, room, scene, path):
        """The bytes of a file for the page. It is read on a thread of its own, because it can lie on a slow disk."""
        mac = self.mac()
        mac['check'](self.store.db, room, scene)
        most = mac['WHOLE' if path.lower().endswith('.json') else 'ASSET']   # a whole scene has its pictures in it
        def read():
            pages, why = None, None
            try:
                with places.read(path, picked=True) as file:
                    size = os.fstat(file.fileno()).st_size
                    raw = file.read(most + 1)
                if len(raw) != min(size, most + 1): raise ValueError('This file is just being changed by another program. Try again.')
                pages = [mac['imported'](scene, files.clean(path), raw)]
            except OSError: why = ValueError('This file could not be opened. It may be in use by another program.')
            except Exception as e: why = e
            self.later(lambda: [] if self.closed or self.store.current != room else pages or self.failed(room, scene, why, 'sceneImport'))
        threading.Thread(target=read, daemon=True).start()
        return []

    # ---- the model

    def ask(self, room, scene, text):
        """Asks the model inside DENBOX AI for changes of a scene, never another one."""
        self.mac()['check'](self.store.db, room, scene)
        entry = self.linked.model(room)
        if not entry: raise ValueError(NONE)
        if self.answers.job or self.linked.mine: raise ValueError(BUSY)
        loaded = self.answers.loaded
        context, short = memory.plan(memory.look(entry['path']), loaded.holds())
        if loaded.ready(entry['path']) and loaded.context > context: context, short = loaded.context, ''
        if not context: raise ValueError(short)
        task = self.answers.job = self.asking = Task(self, room, scene, text, entry['path'], context)
        loaded.do(lambda: self.run(task))
        return [{'scene': {'busy': 'Waiting for the model'}}]

    def run(self, task):
        """On the thread of the model."""
        status = lambda text: self.later(lambda: [{'scene': {'busy': text.rstrip('…')}}] if self.asking is task else [])
        loaded = self.answers.loaded
        try:
            task.model, _ = loaded.get(task.path, task.context, status, task.model)
            if task.stopped: raise engine.Stopped()
            status('Working out the change')
            said = ''
            for step in task.model.stream([dict(role='user', content=task.text)], REPLY, False):
                if not step.thought: said += step.text
                if len(said) > SAID: break
            task.reply = contract.mended(said).rpartition('</think>')[2].replace('<|im_end|>', '').strip()[:SAID]
        except engine.Stopped: task.stopped = True
        except Exception as e:
            task.why = str(e) if isinstance(e, engine.EngineError) else 'The model could not be used.'
            if not isinstance(e, engine.EngineError): linkedwin.said(e)
            if not isinstance(e, engine.TooLong): loaded.unload()
        task.over.set()
        if task.model is loaded.model and not task.model.alive(): loaded.unload()
        self.later(lambda: self.ended(task))

    def ended(self, task):
        if self.closed or self.answers.job is not task: return []
        self.answers.job = None
        if self.asking not in (task, None): return []
        self.asking = None
        if task.stopped or self.store.current != task.room: return [idle()]
        if task.reply: return [idle(), {'scene': {'reply': task.reply, 'id': task.scene}}]
        return [idle(), *self.failed(task.room, task.scene, ValueError(task.why or 'The model ended without an answer.'), 'ask')]

    def stop(self):
        task, self.asking = self.asking, None
        if task and self.answers.job is task: task.stop()
        return [idle()]

    def close(self):
        """Before the store is closed: what is still being read comes to nothing. answers.close() ends the model."""
        self.closed, self.asking = True, None
        self.parts.clear()
