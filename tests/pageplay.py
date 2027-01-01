"""The page and the host beside the real loop of the service, for tests and for engines/demos.py: they draw and answer as page/engine.js and host/adapter.js do. No window is opened."""
import json, os, queue, threading, time

import contract, denbox_service


class Page:
    """The service on a thread of its own, and the page and the host beside it."""
    def __init__(self, store):
        """store: where store.py is, in the source or in an app."""
        theirs, ours = os.pipe(); back, out = os.pipe()
        self.out, self.back, self.number, self.ask, self.lock = os.fdopen(ours, 'wb'), os.fdopen(back, 'rb'), 0, 100, threading.Lock()
        self.replies, self.steps, self.rows, self.says, self.dev, self.stood, self.engine = {}, [], [], [], {}, [], []
        self.draws, self.breaks, self.room, self.on = True, False, None, True
        ready = queue.SimpleQueue()
        def run():
            with os.fdopen(theirs, 'rb') as i, os.fdopen(out, 'wb') as o:
                self.service = denbox_service.Service(str(store))
                try: denbox_service.serve(self.service, i, o)
                finally: self.service.close()
        def read():
            for line in self.back:
                v = contract.answer(line.rstrip())
                if v['type'] == 'ready': ready.put(1); continue
                for p in v.get('pages', ()): self.heard(p)
                if v['type'] == 'reply': self.replies[v['id']] = v['pages']
        self.thread, self.reader = threading.Thread(target=run), threading.Thread(target=read); self.thread.start(); self.reader.start(); ready.get(timeout=20)

    def send(self, **body):
        with self.lock:
            self.number += 1; n = self.number
            if self.out.closed: return n   # the app is closed, and the page heard its last words
            self.out.write(contract.line(type='request', id=n, body=body) + b'\n'); self.out.flush()
        return n
    def do(self, **body):
        n = self.send(**body); self.until(lambda: n in self.replies); return self.replies.pop(n)
    def until(self, what, seconds=20):
        end = time.monotonic() + seconds
        while not (v := what()):
            if time.monotonic() > end: raise AssertionError('it did not happen: %s' % dict(rows=[r[:3] for r in self.rows], says=self.says, counts=self.care.desk.counts, left=dict(self.care.desk.left), unsure=self.care.desk.unsure))
            time.sleep(.02)
        return v

    def heard(self, p):
        self.steps.append(p)
        if 'dev' in p: self.dev[p['dev']['id']] = p['dev']
        if 'engine' in p: self.engine.append(p['engine'])
        if 'engineSays' in p: self.says.append(p['engineSays'])
        if 'pageLook' in p:
            a = p['pageLook']; text = {r[0]: r[2] for r in self.rows}.get(a['turn'])
            self.send(action='seen', on=self.on, ask=a['ask'], room=self.room, there=a['turn'] in {r[0] for r in self.rows}, done=text is not None, chars=len((text or '').strip()))
        if 'rows' in p:
            if self.breaks: self.breaks = False; self.send(action='seen', on=True, room=self.room or p['current'], refused=True); return
            self.room = p['current']
            if not self.draws and not p.get('again'): return   # the answer went lost on its way: the page still shows what it had
            self.rows = p['rows']; texts = {r[0]: r[2] for r in self.rows}
            for turn, revision in p.get('awaits') or ():
                if texts.get(turn) is not None: self.stood.append(turn); self.op('drawn', turn=turn, revision=revision, chars=len(texts[turn]))

    def op(self, op, action='engine', **args): self.ask += 1; self.send(action=action, op=op, id=self.ask, data=json.dumps(args)); return self.ask
    def engine_does(self, op, action='engine', **args): n = self.op(op, action, **args); self.until(lambda: n in self.dev); return self.dev[n]
    def press(self, n): self.send(action='chosen', ask=self.says[-1]['ask'], n=n)

    @property
    def care(self): return self.service.engine.care
    def quiet(self): self.until(lambda: not self.care.desk.running and not self.service.answers.job)
    def fired(self, rule): c = self.care.desk.counts.get(rule, {}); return c.get('fired', 0), c.get('mended', 0)
    def end(self): self.out.close(); self.thread.join(30); assert not self.thread.is_alive(); self.reader.join(10); self.back.close()
    def steps_of(self, name): return [p[name] for p in self.steps if name in p]
