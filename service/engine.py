"""Runs a GGUF model with our own build of llama.cpp's server (engines/build.*) and gives its answer step by step.

In the app only between.py uses this, inside the container of guard.py. The server is then in the host's Job Object, too: Windows ends it when the
service or the host ends in any way.
It listens on 127.0.0.1 only, on a free port Windows picks, and wants a key made for this start. The conversation travels only in a
request to it, never on a command line, and is not logged.
"""
import collections, http.client, json, os, pathlib, re, secrets, socket, subprocess, threading

PROGRAM, VERSION = 'llama-server.exe', '1.2.0'   # the version is that of engines/built.json; the manifest of the built-in engine names the oldest one that it needs
# As on the Mac (llamacpp.py): one answer at a time, no page, nothing from the internet, no list of what it is doing.
# `--load-mode none`: the file is read, not mapped. Otherwise the engine keeps the mapped file beside its own copy of the weights, see memory.py.
# `--batch-size`: the prompt is read in steps of so many tokens. After each one the engine says how far it is and looks whether it was stopped; on a slow PC the usual 2048 take two minutes.
OPTIONS = ('--load-mode', 'none', '--batch-size', '64', '--ubatch-size', '64', '--parallel', '1', '--cache-ram', '0', '--no-ui', '--no-slots', '--offline', '--no-warmup', '--cors-origins', 'localhost', '--no-cors-credentials', '--log-colors', 'off', '--log-verbosity', '3')
KEPT = ('SystemRoot', 'SystemDrive', 'TEMP', 'TMP', 'NUMBER_OF_PROCESSORS')   # nothing else of the person's environment, and no setting that could make it load other parts
KEEP = 32   # tokens in a row that are worth moving, see `goes_on`
BROKEN = 'The model engine stopped in the middle of the answer. This PC may be short of memory: close other programs and try again.'


# What is in the way here says nothing about a model.
NO_ENGINE = 'This copy of DENBOX AI has no model engine.'
MISSING = 'A file of the model engine, or a part of Windows that it needs, is missing. Install or unpack DENBOX AI again.'


class EngineError(ValueError):
    """The text is for the person."""


class TooLong(EngineError):
    """The conversation does not fit into the context. With fewer messages it may."""


class Stopped(Exception):
    """The person stopped the answer or the start. When close() was the reason, the server has ended: its memory is free and the model file is no longer open."""


# `thought`: reasoning, not the answer. `cut`: the answer reached its limit. `total`: not 0 while the engine still reads. Then `prompt` of so many tokens are done, `tokens` of these it knew from before, and `speed` is that of the reading.
Step = collections.namedtuple('Step', 'text thought tokens speed prompt cut total', defaults=(False, 0, 0.0, 0, False, 0))


def why(log, code):
    """One sentence from the last lines of a server that did not start. Paths are left out."""
    text = '\n'.join(log)
    if re.search(r'failed to allocate|out of memory|insufficient memory|bad allocation', text, re.I): return 'There is not enough free memory for this model. Close other programs, or choose a smaller model.'
    if 'unknown model architecture' in text: return 'The model engine does not support this kind of model.'
    if 'chat template parsing error' in text: return 'The chat template of this model cannot be read, so it was not started.'
    if code == 0xC0000135: return MISSING
    found = re.search(r'error loading model: (?!llama_model_loader: failed to load)(?:error loading model \w+: )?(.+)|gguf_init_from_\w+: (.+)', text)
    said = re.sub(r"'?(?:[A-Za-z]:|\\)?[\\/](?:[^'\n]*[\\/])?([^'\\/\n]+)'?", r'\1', next(filter(None, found.groups()))) if found else ''
    return f'The model engine could not load this model ({" ".join(said.split())[:110] or f"it ended with code {code}"}).'


class Model:
    """One loaded model. One thread asks, one answer at a time; any thread may stop() or close()."""

    def __init__(self, folder, model, context=4096, adapter=None):
        """Only remembers what to start, so that stop() and close() work from the first moment on. `adapter`: a small file with changes to the weights, made for exactly this model."""
        self.folder, self.file, self.context = pathlib.Path(folder).resolve(), pathlib.Path(model).resolve(), int(context)
        self.adapter = pathlib.Path(adapter).resolve() if adapter else None
        self.key, self.server, self.port = secrets.token_urlsafe(32), None, None
        self.lock, self.closed, self.line, self.answer = threading.Lock(), False, None, None

    def __enter__(self):
        try: self.start()
        except BaseException: self.close(); raise
        return self

    def __exit__(self, *_): self.close()

    def command(self): return [str(self.folder / PROGRAM), '--model', str(self.file), '--host', '127.0.0.1', '--port', '0', '--ctx-size', str(self.context), *(['--lora', str(self.adapter)] if self.adapter else []), *OPTIONS]

    def begin(self, env): return subprocess.Popen(self.command(), cwd=self.folder, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))

    def start(self):
        """Returns when the model can answer."""
        if not (self.folder / PROGRAM).is_file(): raise EngineError(NO_ENGINE)
        if not all(f.is_file() for f in (self.file, self.adapter) if f): raise EngineError('The file of this model is not where it was.')
        env = {k: os.environ[k] for k in KEPT if k in os.environ} | dict(LLAMA_API_KEY=self.key)
        with self.lock:
            if self.closed: raise self._stopped()
            self.server = self.begin(env)
        known, last = threading.Event(), collections.deque(maxlen=30)
        def read():   # to the end, or the server would wait for a reader; kept only until it has started
            with self.server.stderr as lines:
                for raw in lines:
                    if self.port: continue
                    last.append(raw.decode('utf-8', 'replace').strip())
                    if found := re.search(r'listening on http://127\.0\.0\.1:(\d+)', last[-1]): self.port = int(found[1]); known.set()
            known.set()
        threading.Thread(target=read, daemon=True).start()
        known.wait()
        if self.closed: raise self._stopped()
        if not self.port: raise EngineError(why(last, self.server.wait()))

    def stop(self, answer):
        """Ends one answer, also when it has not begun yet; the model stays loaded. `answer` is the event that stream() got."""
        with self.lock:
            answer.set()
            if self.answer is answer and self.line: self._hang_up()

    def _stopped(self):
        if self.closed and self.server: self.server.wait()   # its output and its connections close a moment before it has ended
        return Stopped()

    def _hang_up(self):
        try: self.line.shutdown(socket.SHUT_RDWR)   # wakes the thread that reads; the server notices and stops writing
        except OSError: pass

    def close(self):
        """Unloads the model. When this returns, the server has ended."""
        with self.lock:
            self.closed = True
            if self.server and self.server.poll() is None: self.server.kill()   # it has nothing to save
            if self.line: self._hang_up()
        if self.server: self.server.wait()

    def refused(self, raw):
        try: e = json.loads(raw)['error']; text, kind = str(e.get('message') or ''), e.get('type')
        except (ValueError, KeyError, TypeError, AttributeError): text, kind = '', None
        if kind == 'exceed_context_size_error': return TooLong(f'This is too long for the model: it can take in about {self.context * 2 // 3 // 100 * 100} words at once. Shorten the message or start a new chat.')
        return EngineError(f'The model engine refused the request: {text[:140] or "no reason given"}')

    def stream(self, messages, limit, answer=None, vary=0.0, think=False, goes_on=False, schema=None):
        """The answer, step by step. `schema`: a JSON schema that the engine holds the answer to. `vary`: the temperature; with 0 the same question always gets the same answer. `goes_on`: this follows the last answer in the same chat, and nothing was deleted or changed. Then the engine also keeps what it has read behind a place where something was left out, as
        when the oldest messages go. Of its last answer it often keeps only the first words: it cuts what it writes into other tokens than the same text in a message, and reads the rest again. The kept part still has a trace of what was left out, so never after somebody deleted it. `answer`: a new threading.Event, with which stop() can end it. The last step has no text, only the final numbers. After an EngineError the server may still run or not; close() makes sure. Reasoning that was not asked for is left out."""
        body = json.dumps(dict(messages=messages, max_tokens=int(limit), temperature=float(vary), stream=True, timings_per_token=True, return_progress=True, n_cache_reuse=KEEP if goes_on else 0, chat_template_kwargs=dict(enable_thinking=bool(think)),
                               **({} if schema is None else dict(response_format=dict(type='json_schema', json_schema=dict(schema=schema)))))).encode()
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=600)   # straight to this PC: no proxy settings are used
        count, end, t, answer = 0, None, {}, answer or threading.Event()
        over = lambda: self.closed or answer.is_set()
        try:
            c.connect()
            with self.lock:
                if over(): raise self._stopped()
                self.line, self.answer = c.sock, answer
            c.request('POST', '/v1/chat/completions', body, {'Authorization': 'Bearer ' + self.key, 'Content-Type': 'application/json'})
            r = c.getresponse()
            if r.status != 200: raise self.refused(r.read(4000))
            for raw in r:
                if over(): raise self._stopped()
                if not raw.startswith(b'data:') or raw[5:].strip() == b'[DONE]': continue
                v = json.loads(raw[5:])
                if 'error' in v: raise self.refused(raw[5:])
                t = v.get('timings') or t
                if (p := v.get('prompt_progress')) and p['processed'] < p['total']: yield Step('', False, p['cache'], (p['processed'] - p['cache']) * 1000 / p['time_ms'] if p['time_ms'] else 0.0, p['processed'], False, p['total'])
                choice = (v.get('choices') or [{}])[0]
                end, delta = choice.get('finish_reason') or end, choice.get('delta') or {}
                count = max(count, t.get('predicted_n') or 0)
                for name, thought in (('reasoning_content', True), ('content', False)):
                    if delta.get(name) and (think or not thought): yield self._step(delta[name], thought, count, t)
            if over(): raise self._stopped()
            if end is None: raise EngineError(BROKEN)
            yield self._step('', False, count, t, end == 'length')
        except (OSError, http.client.HTTPException, json.JSONDecodeError):
            if over(): raise self._stopped() from None
            raise EngineError(BROKEN) from None
        finally:   # also when nobody reads the answer to its end: the server then stops writing it
            with self.lock: self.line = self.answer = None
            c.close()

    @staticmethod
    def _step(text, thought, count, t, cut=False): return Step(text, thought, count, t.get('predicted_per_second') or 0.0, (t.get('prompt_n') or 0) + (t.get('cache_n') or 0), cut)
