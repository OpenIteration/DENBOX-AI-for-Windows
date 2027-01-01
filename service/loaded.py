"""The model in memory. It stays there after an answer, so that only the first question waits for it. It goes after some minutes without a question, when the
memory of the PC gets short, before another model, before the PC sleeps, when a temporary chat is left, and at the end. As long as it is there, its file is
held and its container may read it; guard.py takes that back when it goes. The built-in engine (builtin.py) makes room for it.

One thread does everything with the model, one thing after the other. Others hand it functions with do(), and may end what it is doing."""
import contextlib, queue, sys, threading, time

import backends, engine, memory, places

IDLE, LONG, LOOK = 300, 1800, 10   # seconds without a question until it goes, and with much free memory: with the model goes what it has read, and on a slow PC a long chat takes minutes to read again; how often the memory is looked at


def plenty():
    """Whether a quarter of the memory is free beside the model."""
    now, total = memory.free()
    return now is not None and now > total / 4


def short():
    """Whether other programs need the memory more: less than a sixteenth of it is free."""
    now, total = memory.free()
    return now is not None and now < total / 16


class Loaded:
    def __init__(self): self.todo, self.thread, self.model, self.path, self.context, self.held, self.used, self.why = None, None, None, None, 0, None, 0, ''; self.beside, self.coming, self.doing = None, False, False   # `beside`: the built-in engine, a builtin.Engine; `coming`: a model is being loaded

    def do(self, what):
        if not self.thread:
            self.todo = queue.SimpleQueue()
            self.thread = threading.Thread(target=self.run, args=(self.todo,), daemon=True); self.thread.start()
        self.todo.put(what)

    def run(self, todo):
        while True:
            try: what = todo.get(timeout=LOOK if self.held else None)
            except queue.Empty:
                tight = short()
                if tight and self.beside and self.beside.holds(): self.beside.leave(); continue   # it goes first
                if not tight and (quiet := time.monotonic() - self.used) <= (LONG if quiet > IDLE and plenty() else IDLE): continue
                what = self.unload
                if tight: self.why = ' again, because memory was short'   # for the next question, which has to wait
            self.doing = True
            try: (what or self.unload)()
            except Exception as e: print('answer:', type(e).__name__, file=sys.stderr, flush=True)
            finally: self.doing = False
            if not what: return
            self.used = time.monotonic()

    def wanted(self):
        """Whether something of the person is being done with the model, or waits for it."""
        todo = self.todo; return self.doing or bool(todo and not todo.empty())

    def ready(self, path): return bool(self.held) and self.path == path and self.model.alive()

    def holds(self):
        """Bytes that would be free again without it, at least."""
        also = self.beside.holds() if self.beside else 0   # it goes when its room is needed
        try: return also + (memory.fit(memory.look(self.path), self.context, 0)['low'] if self.held else 0)
        except OSError: return also

    # ---- on the thread of the model

    def get(self, path, context, status, model):
        """The loaded model for this file and context, and whether it was loaded just now. `model`: a new guard.Model for it, which others may close() while it loads."""
        if self.ready(path) and self.context == context: return self.model, False
        self.unload(); self.coming = True
        try: return self.load(path, context, status, model)
        finally: self.coming = False

    def load(self, path, context, status, model):
        if self.beside:
            with contextlib.suppress(OSError): self.beside.room(memory.need(memory.look(path), context))
        with contextlib.ExitStack() as held:
            status('Checking the model file…')
            file = held.enter_context(places.still(path))   # nobody can change the file while this is open
            if not backends.known(file, lambda: model.closed): raise engine.EngineError(backends.only())
            status(f'Loading the model{self.why}…')
            held.enter_context(model)
            self.model, self.path, self.context = model, path, context
            self.held, self.why = held.pop_all(), ''
        return model, True

    def unload(self):
        """Afterwards its memory is free, its file is not held any more, and the rights of the file are as before."""
        held, self.held = self.held, None
        if held: held.close()

    # ---- on any other thread

    def drop(self):
        """Unloads it when the answer that is being written, if any, is done."""
        if self.thread: self.do(self.unload)

    def end(self):
        """Whatever the model is doing ends now, and nothing comes after it. A model that is still loading is ended by its own close()."""
        thread, self.thread = self.thread, None
        if not thread: return
        if self.held: self.model.close()
        self.todo.put(None)
        thread.join(15)
