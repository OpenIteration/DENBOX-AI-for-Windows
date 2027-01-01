"""Answers from another AI program that the owner already runs: Ollama or LM Studio. Opt-in, one address for each program.

DENBOX talks only to the address the owner typed and pressed Connect for. It never searches for programs or ports, never follows a
redirect, uses no proxy, and never falls back to another engine. An address outside this Mac needs a second, separate yes.
What the other program does with a conversation is up to that program: it can keep it, or pass it to its own online service. So
these engines are not used for legal cases, Knowledge, live voice or coding tasks, nor for a chat that holds any of it (outgoing.py), and models that Ollama itself marks as running
online are not offered. The interfaces and the dates they were read are in docs/RUNTIMES.md."""
import http.client, ipaddress, json, os, pathlib, re, runpy, ssl, time, urllib.parse

FLIGHT = runpy.run_path(str(pathlib.Path(__file__).with_name('flight.py')))['shared']()
FILE = pathlib.Path('servers.json')      # {kind: {address, confirmed}}: the connections the owner made
REPLY = 16 << 20                         # bytes: the longest list or description that is read
LINE = 1 << 20                           # and the longest step of an answer
WINDOW = 32768
EXTRA = 8192                             # tokens for reasoning that nobody asked for, beside the words of the answer


class ServerError(ValueError):
    """The text is for the owner."""


class Gone(ServerError):
    """Nothing usable answers at the address."""


class Elsewhere(ServerError):
    """The address is not on this Mac and was not confirmed as such."""


def address(text, port):
    """(address as DENBOX writes it, whether it is on this Mac). Only http or https, a host and a port.
    port: that of the program, for an address without one. With https:// it is 443, as everywhere: something else then stands before the program."""
    text = str(text or '').strip()[:300]; bad = ServerError('That is not an address DENBOX AI can use. Write it like 127.0.0.1:%d.' % port)
    try:
        u = urllib.parse.urlsplit(text if '://' in text else 'http://' + text); host, given = u.hostname or '', u.port
    except ValueError: raise bad
    if u.scheme not in ('http', 'https') or u.username is not None or u.password is not None or u.path not in ('', '/') or u.query or u.fragment or not host or given == 0: raise bad
    if host == 'localhost': host = '127.0.0.1'   # not looked up: this name means this Mac
    try:
        ip = ipaddress.ip_address(host); ip = getattr(ip, 'ipv4_mapped', None) or ip
        if ip.is_unspecified or ip.is_multicast or getattr(ip, 'scope_id', None): raise bad
        host, local = '[%s]' % ip if ip.version == 6 else str(ip), ip.is_loopback
    except ServerError: raise
    except ValueError:
        if not re.fullmatch(r'(?=.*[a-z])[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*', host) or len(host) > 253 or re.fullmatch(r'(0x[0-9a-f]*|\d+)', host.split('.')[-1]): raise bad   # numbers written in other ways are not names
        local = False    # also a name that leads to this Mac today: it can lead elsewhere tomorrow
    return '%s://%s:%d' % (u.scheme, host, given or (443 if u.scheme == 'https' else port)), local


def plain(text, most=140):
    """A text from the other program, safe to show: one line, no control characters, no long secrets of ours in it."""
    return ' '.join(''.join(c if c.isprintable() else ' ' for c in str(text)).split())[:most]


def connections():
    try: v = json.loads(FILE.read_text())
    except (OSError, ValueError, RecursionError): return {}
    return {k: c for k, c in v.items() if k in KINDS and isinstance(c, dict) and isinstance(c.get('address'), str)} if isinstance(v, dict) else {}


def _keep(v):
    tmp = FILE.with_name('.servers.tmp'); tmp.write_text(json.dumps(v)); tmp.replace(FILE)


class Link:
    """One program at one address."""
    def __init__(self, kind, where, token=''):
        self.kind, self.where, self.token = kind, where, token; self.name = KINDS[kind]['name']; self.at = where.split('://')[1]

    def fail(self, text, kind=ServerError): return kind(text.replace('NAME', self.name).replace('WHERE', self.at))

    def _open(self, method, path, body=None, wait=15):
        """One request to this address and no other: http.client follows no redirect and reads no proxy setting."""
        u = urllib.parse.urlsplit(self.where)
        c = http.client.HTTPSConnection(u.hostname, u.port, timeout=5, context=ssl.create_default_context()) if u.scheme == 'https' else http.client.HTTPConnection(u.hostname, u.port, timeout=5)
        there = False   # whether something took the connection
        try: FLIGHT.hold(FLIGHT.out('D30', here=u.hostname in ('127.0.0.1', '::1', 'localhost'), to=self.where), c)
        except FLIGHT.Grounded as e: raise self.fail(str(e))
        try:
            c.connect(); there = True; c.sock.settimeout(wait)
            c.request(method, path, None if body is None else json.dumps(body).encode(),
                      {'Accept': 'application/json', **({'Content-Type': 'application/json'} if body is not None else {}), **({'Authorization': 'Bearer ' + self.token} if self.token else {})})
            r = c.getresponse()
        except (OSError, http.client.HTTPException) as e:
            if FLIGHT.was_cut(c): c.close(); raise self.fail(str(FLIGHT.Grounded('D30')))
            c.close(); raise self.fail('The certificate of WHERE is not valid, so nothing was sent.' if isinstance(e, ssl.SSLCertVerificationError) else
                                       'No encrypted connection answers at WHERE, so nothing was sent. If NAME does not use https there, write the address with http:// in Preferences, Models.' if isinstance(e, ssl.SSLError) and not there else
                                       SLOW if there and isinstance(e, TimeoutError) and wait > 60 else 'NAME at WHERE answers too slowly. Try again in a moment.' if there and isinstance(e, TimeoutError) else
                                       'NAME does not answer at WHERE. Start NAME, or check its address in Preferences, Models.', Gone)
        if 300 <= r.status < 400:
            c.close(); raise self.fail('What answers at WHERE points to another address. DENBOX AI does not follow it, so nothing more was sent.', Gone)
        return c, r

    def ask(self, method, path, body=None, missing=False):
        """A short exchange with JSON on both sides. missing: a page that is not there gives None instead of an error."""
        c, r = self._open(method, path, body); end = time.time() + 30; raw = b''
        try:
            while len(raw) <= REPLY and (part := r.read1(65536)):
                raw += part
                if time.time() > end: raise self.fail('NAME at WHERE answers too slowly.')
        except (OSError, http.client.HTTPException): raise self.fail('The connection to NAME at WHERE broke off. Try again.')
        finally: c.close()
        if len(raw) > REPLY: raise self.fail('What answers at WHERE sent far more than a NAME reply, so it was not read.')
        if missing and r.status in (400, 404, 405, 501): return None
        try: v = json.loads(raw)
        except (ValueError, RecursionError): v = None
        if r.status != 200: raise self.refused(r.status, v)
        if not isinstance(v, dict): raise self.fail('Something answers at WHERE, but it is not NAME.')
        return v

    def refused(self, status, v):
        e = v.get('error') if isinstance(v, dict) else None; e = e.get('message') if isinstance(e, dict) else e
        if status in (401, 403) and KINDS[self.kind].get('key'): return self.fail('NAME did not accept the key. Enter the right one in Preferences, Models.' if self.token else 'NAME asks for a key (API token). Make one in NAME, Developer, Server Settings, and enter it in Preferences, Models.')
        if status == 404 and not e: return self.fail('Something answers at WHERE, but it is not NAME, or an old version of it.')
        long = ' That is too long for this model to read at once. Send a shorter message or fewer files, or ask about one part at a time.' if re.search(r'\bcontext (length|size|window)\b', str(e or '')) else ''
        return self.fail('NAME refused: ' + (plain(e) if e else 'it answered with code %d' % status) + '.' * (not str(e or '').endswith('.')) + long)

    def lines(self, path, body):
        """The steps of an answer as they come in. Closing this closes the connection, which is how both programs are told to stop."""
        c, r = self._open('POST', path, body, wait=460); begun = False   # the first step can take minutes: the program may load the model first
        try:
            if r.status != 200:
                try: v = json.loads(r.read(LINE))
                except (ValueError, RecursionError): v = None
                raise self.refused(r.status, v)
            while raw := r.readline(LINE + 1):
                if len(raw) > LINE: raise self.fail('NAME sent something that is not an answer, so it was ended.')
                if raw.strip(): begun = True; yield raw
            if FLIGHT.was_cut(c): raise self.fail(CUT)
        except (OSError, http.client.HTTPException) as e: raise self.fail(CUT if FLIGHT.was_cut(c) else SLOW if isinstance(e, TimeoutError) and not begun else LOST)
        finally: c.close()

    def step(self, raw):
        try: v = json.loads(raw)
        except (ValueError, RecursionError): v = None
        if not isinstance(v, dict): raise self.fail('NAME sent something that is not an answer, so it was ended.')
        if v.get('error'): raise self.refused(200, v)
        return v


SLOW = 'NAME at WHERE took too long to begin its answer. It may still be loading the model. Try again in a few minutes, or choose a smaller model in Preferences, Models.'
CUT = 'Flight mode was turned on, so the connection to NAME was ended.'
LOST = 'The connection to NAME was lost in the middle of the answer. Nothing was sent anywhere else. Check that NAME is running, then try again.'
count = lambda v: v if type(v) is int and 0 <= v < 2**53 else 0
words = lambda v: v if isinstance(v, str) else ''


class Ollama(Link):
    """docs.ollama.com/api: /api/version, /api/tags, /api/show, /api/chat."""
    def version(self):
        """What it says its version is, or None: an unknown version is shown as unknown and nothing is assumed about it."""
        try: v = self.ask('GET', '/api/version', missing=True)
        except Gone: raise
        except ServerError: return None
        v = (v or {}).get('version'); return v if isinstance(v, str) and re.fullmatch(r'[0-9][0-9A-Za-z.+-]{0,39}', v) else None

    def models(self):
        rows = self.ask('GET', '/api/tags').get('models')
        if not isinstance(rows, list): raise self.fail('Something answers at WHERE, but it is not NAME.')
        return [self._row(m) for m in rows[:500] if isinstance(m, dict) and isinstance(m.get('name'), str) and 0 < len(m['name']) <= 200 and m['name'].isprintable()]

    def _row(self, m):
        d = m['details'] if isinstance(m.get('details'), dict) else {}; can = m.get('capabilities')
        digest = m.get('digest'); digest = digest.removeprefix('sha256:') if isinstance(digest, str) else ''
        why = ('Runs online at Ollama, not on this Mac, so it is not offered.' if online(m) else
               'Does not answer messages (it is for search).' if isinstance(can, list) and can and 'completion' not in can else '')
        return dict(model=m['name'], size=count(m.get('size')) or None, digest=digest if re.fullmatch(r'[0-9a-f]{12,64}', digest) else None,
                    label=plain(' · '.join(str(d[k]) for k in ('parameter_size', 'quantization_level') if isinstance(d.get(k), str) and d[k]), 40), why=why)

    def look(self, model):
        """What the workers need to know about one model, asked again before each answer. Refuses one that cannot be used."""
        row = next((m for m in self.models() if m['model'] == model), None)
        if not row: raise self.fail('NAME at WHERE no longer has the model “%s”. Choose another one in Preferences, Models.' % plain(model, 60))
        if row['why']: raise self.fail('“%s” cannot be used: ' % plain(model, 60) + row['why'])
        v = self.ask('POST', '/api/show', dict(model=model)); can = v.get('capabilities') if isinstance(v.get('capabilities'), list) else []
        if online(v): raise self.fail('“%s” runs online at Ollama, not on this Mac, so it is not used.' % plain(model, 60))
        if can and 'completion' not in can: raise self.fail('“%s” does not answer messages.' % plain(model, 60))
        info = v['model_info'] if isinstance(v.get('model_info'), dict) else {}
        ways = v['thinking'].get('values') if isinstance(v.get('thinking'), dict) else None   # newer versions say how it can think. Without false it always does
        return dict(digest=row['digest'], context=max((count(n) for k, n in info.items() if k.endswith('.context_length')), default=0) or None, thinks='thinking' in can, reasons=isinstance(ways, list) and bool(ways) and False not in ways)

    def steps(self, entry, messages, limit, temperature, think, extra=0):
        """(reasoning, text, why it ended or None, numbers) for each step. extra: tokens for reasoning on top of the limit, as far as there is room."""
        size = window(messages, limit, entry.get('context')); limit += max(0, min(extra, size - careful(messages) - limit))   # in the same window: for a larger one the model would be loaded again
        body = dict(model=entry['model'], messages=messages, stream=True, options=dict(temperature=temperature, num_predict=limit, num_ctx=size),
                    truncate=False, shift=False)   # too long is then an error. Otherwise Ollama leaves out the beginning and does not say so
        if entry.get('thinks'): body['think'] = think
        for raw in self.lines('/api/chat', body):
            v = self.step(raw); m = v['message'] if isinstance(v.get('message'), dict) else {}
            if online(v): raise self.fail('NAME passed this on to an online service, so the answer was ended.')
            took = count(v.get('eval_duration')) / 1e9; n = count(v.get('eval_count'))
            done = v.get('done') is True
            yield words(m.get('thinking')), words(m.get('content')), (words(v.get('done_reason')) or 'stop') if done else None, dict(tokens=n, speed=n / took if took else 0.0, read=count(v.get('prompt_eval_count')))
            if done: return


def online(m):
    """Whether Ollama itself says that a model runs at its online service."""
    return bool(m.get('remote_host') or m.get('remote_model')) or bool(re.search(r'[:-]cloud$', str(m.get('name') or m.get('model') or '')))


class LMStudio(Link):
    """lmstudio.ai/docs/developer: the model list of /api/v1 (LM Studio 0.4.0 and later), and /v1/chat/completions, which takes a whole
    conversation. The chat of /api/v1 takes only one message and has LM Studio store the conversation, so it is not used."""
    def version(self): return None   # it has no way to ask

    def _all(self):
        v = self.ask('GET', '/api/v1/models'); rows = v.get('models')
        if isinstance(rows, list): return [m for m in rows[:500] if isinstance(m, dict) and isinstance(m.get('key'), str) and 0 < len(m['key']) <= 200 and m['key'].isprintable()]
        raise self.fail('NAME at WHERE is too old, or something else answers there. DENBOX AI needs LM Studio 0.4.0 or later.')

    def models(self): return [self._row(m) for m in self._all()]

    def _row(self, m):
        q = m['quantization'].get('name') if isinstance(m.get('quantization'), dict) else None
        return dict(model=m['key'], size=count(m.get('size_bytes')) or None, digest=None, label=plain(' · '.join(x for x in (m.get('params_string'), q) if isinstance(x, str) and x), 40),
                    why='' if m.get('type') == 'llm' else 'Does not answer messages (it is for search or decisions).')

    def look(self, model):
        m = next((m for m in self._all() if m['key'] == model), None)
        if not m: raise self.fail('NAME at WHERE no longer has the model “%s”. Choose another one in Preferences, Models.' % plain(model, 60))
        if self._row(m)['why']: raise self.fail('“%s” does not answer messages.' % plain(model, 60))
        way = m['capabilities'].get('reasoning') if isinstance(m.get('capabilities'), dict) else None
        reasons = isinstance(way, dict) and way.get('default') != 'off'   # before every answer. Only some versions and models let a request switch it off, so it gets room instead
        loaded = [count(i['config'].get('context_length')) for i in m['loaded_instances'] if isinstance(i, dict) and isinstance(i.get('config'), dict)] if isinstance(m.get('loaded_instances'), list) else []
        return dict(digest=None, context=count(m.get('max_context_length')) or None, loaded=min((n for n in loaded if n), default=None), thinks=False, reasons=reasons)

    def steps(self, entry, messages, limit, temperature, think, extra=0):
        room = entry.get('loaded')   # set in LM Studio. If a conversation cannot fit, LM Studio might leave a part out without saying so
        if room and sum(len(m['content']) for m in messages) // 6 > room:
            raise self.fail('This is too long: NAME loaded the model with room for %d tokens. Load it there with a longer context, or start a new chat.' % room)
        why, done, last = None, False, dict(tokens=0, speed=0.0, read=0); limit += max(0, min(extra, room - careful(messages) - limit)) if room else extra
        for raw in self.lines('/v1/chat/completions', dict(model=entry['model'], messages=messages, temperature=temperature, max_tokens=limit, stream=True, stream_options=dict(include_usage=True))):
            if not raw.startswith(b'data:'):
                if raw.startswith((b'event:', b'id:', b'retry:', b':')): continue
                self.step(raw); continue      # an error can come as plain JSON
            if raw[5:].strip() == b'[DONE]': done = True; break
            v = self.step(raw[5:]); use = v['usage'] if isinstance(v.get('usage'), dict) else {}
            last = dict(tokens=count(use.get('completion_tokens')) or last['tokens'], speed=0.0, read=count(use.get('prompt_tokens')) or last['read'])
            c = v['choices'][0] if isinstance(v.get('choices'), list) and v['choices'] and isinstance(v['choices'][0], dict) else {}
            d = c['delta'] if isinstance(c.get('delta'), dict) else {}; why = words(c.get('finish_reason')) or why
            yield words(d.get('reasoning_content')) or words(d.get('reasoning')), words(d.get('content')), None, last
        if done or why: yield '', '', why or 'stop', last   # the numbers come after the last word


KINDS = {'ollama': dict(name='Ollama', port=11434, link=Ollama, about='Models that Ollama marks as running online are not offered.'),
         'lmstudio': dict(name='LM Studio', port=1234, link=LMStudio, key=True, about='If LM Link is on in LM Studio, a model can run on another of your devices, and LM Studio does not say so. It also does not say its version.')}


def careful(messages):
    """How many tokens these messages have at most, without the program's own count: tokens() in backends.py, which counts each digit and sign by itself."""
    count = runpy.run_path(str(pathlib.Path(__file__).resolve().with_name('backends.py')))['tokens']; return sum(count(m['content']) for m in messages) + 200


def window(messages, limit, most):
    """How much conversation the program should make room for: HARBOR_CONTEXT if set, else the smallest of 8, 16 or 32 thousand
    tokens that surely holds this one. It takes that memory itself, and loads the model again when the size changes."""
    try: want = int(os.environ.get('HARBOR_CONTEXT') or 0)
    except ValueError: want = 0
    if want <= 0:
        need = careful(messages) + limit; want = next((n for n in (8192, 16384) if need <= n), WINDOW)
    return max(512, min(want, most or want))


def link(kind, where, token=''): return KINDS[kind]['link'](kind, where, token)


def connect(kind, text, confirmed=False, token=''):
    """The owner pressed Connect. Nothing is asked of an address outside this Mac before they confirmed it."""
    if kind not in KINDS: raise ServerError('Unknown program.')
    where, local = address(text, KINDS[kind]['port'])
    if token and not re.fullmatch(r'[!-~]{1,400}', token): raise ServerError('That does not look like a key.')
    if not local and confirmed is not True:
        raise Elsewhere('%s is not this Mac. Your conversations would be sent there%s. Connect only to a computer you control. You would see the exact text and decide before each answer.' % (where.split('://')[1], ' without encryption' if where.startswith('http:') else ''))
    l = link(kind, where, token); version = l.version(); rows = l.models()
    have = connections(); have[kind] = dict(address=where, confirmed=not local); _keep(have)
    return dict(state(kind), version=version, models=rows)


def forget(kind):
    have = connections(); have.pop(kind, None); _keep(have)


def state(kind):
    c = connections().get(kind); k = KINDS[kind]
    return dict(kind=kind, name=k['name'], port=k['port'], about=k['about'], key=k.get('key', False), address=c['address'] if c else None, local=not c['confirmed'] if c else True)


def trouble(entry):
    """Why the chosen model of another program cannot be asked, from the records alone, or ''."""
    kind = entry.get('runtime'); c = connections().get(kind)
    if not c: return 'DENBOX AI is no longer connected to %s.' % KINDS[kind]['name'] + REPAIR
    if c['address'] != entry.get('address'): return 'The address of %s changed, so its model must be chosen again.' % KINDS[kind]['name'] + REPAIR
    try: where, local = address(c['address'], KINDS[kind]['port'])   # the file could have been changed by hand
    except ServerError: return 'The address of %s is damaged.' % KINDS[kind]['name'] + REPAIR
    return '' if local or c.get('confirmed') is True else 'The address of %s was not confirmed.' % KINDS[kind]['name'] + REPAIR


REPAIR = ' Open Preferences, Models.'


def choose(kind, model, token=''):
    """The record of a model of a connected program, after asking the program about it."""
    c = connections().get(kind)
    if not c: raise ServerError('Connect to the program first.')
    model = str(model)[:200]; known = link(kind, c['address'], token).look(model)
    return dict(runtime=kind, key=kind + ':' + model, model=model, address=c['address'], **known)


class Step:
    """One step of an answer, in the shape the other engines give."""
    cut = False

    def __init__(self, text, n, speed=0.0, read=0): self.text, self.count, self.generation_tps, self.prompt_tokens = text, n, speed, read


THINKS = pathlib.Path('thinking-models.json')   # hosted models that were seen to think before each answer. Only their names
WHOLE = {'stop', 'eos', 'eos_token', 'end_turn', 'stop_sequence', 'stop_token', 'complete', 'completed', 'tool_calls', 'tool_use', 'function_call'}   # the words with which a program or service says that an answer came to its own end
FULL = {'length', 'max_tokens', 'max_output_tokens', 'max_new_tokens', 'model_length'}                                                                    # and that the room for it was used up
RULES = re.compile(r'filter|safety|policy|refus|blocked|moderat|prohibit|recitation|guardrail', re.I)


def thinkers():
    """The hosted models that think before each answer, as far as it was seen."""
    try: v = json.loads(THINKS.read_text())
    except (OSError, ValueError, RecursionError): return []
    return [m for m in v if isinstance(m, str)] if isinstance(v, list) else []


def joined(text):
    """A text in which the two halves of an emoji stand together again, and a half without its other one is the sign for something unreadable: nothing can store or show a half."""
    return text.encode('utf-16', 'surrogatepass').decode('utf-16', 'replace') if re.search('[\ud800-\udfff]', text) else text


class Halves:
    """Joins an emoji that came in two pieces: a first half at the end of a piece is held back until the next one."""
    def __init__(self): self.kept = ''
    def __call__(self, text, last=False):
        text, self.kept = self.kept + text, ''
        if not last and text and '\ud800' <= text[-1] <= '\udbff': text, self.kept = text[:-1], text[-1]
        return joined(text)


class Told:
    """The steps (reasoning, text, why it ended or None, numbers) of a program or a service that DENBOX AI does not run, as the steps of an answer: for Model
    below and the one in cloud.py. Reasoning is told apart from the words, and an answer that did not come to its end is never given as a whole one."""
    reasons = False   # it reasons without being asked to, as its description says or as it was seen to do. From then on it gets EXTRA room, or a short answer would be used up by it

    def extra(self, think): return EXTRA if self.reasons and not think else 0

    def told(self, steps, limit, think, fail, lost):
        n, spoken, size, said, mused, open_, end, last = 0, 0, 0, False, False, think, None, {}; first = None; split = Inline(); most = limit + self.extra(think)
        sort = lambda e: 'length' if e.lower() in FULL else 'stop' if e.lower() in WHOLE else e; a, b = Halves(), Halves()
        speed = lambda: last.get('speed') or (n / max(.01, time.monotonic() - first) if n > 1 else 0.0)
        try:
            for thought, text, why, last in steps:
                thought, text = a(thought, why is not None), b(text, why is not None)
                more, text = split(text, why is not None); thought += more; end = why and sort(why)
                mused = mused or bool(thought.strip())
                if thought.strip() and not think: self.reasons = True
                if thought or text: n += 1; first = first or time.monotonic()
                spoken += bool(text); size += len(thought) + len(text); out = thought if think else ''
                if text.strip() and open_: out += '</think>'; open_ = False
                if text and not open_: out += text; said = said or bool(text.strip())
                if thought or text: yield Step(out, max(n, last.get('tokens') or 0), speed(), last.get('read') or 0)
                if end: break
                if n > most + 64 or spoken > limit + 64 or size > most * 40 + 10000: end = 'length'; break   # it does not keep to the length it was given
        finally: steps.close()
        if end is None: raise fail(lost)
        if end not in ('stop', 'length'):   # what came stays on the screen, and the reason stands below it: half an answer is never given as a whole one
            if RULES.search(end): raise fail('NAME stopped this answer because of its content rules.' if said else 'NAME gave no answer because of its content rules. The same question will probably end the same way.')
            raise fail('NAME ended this answer before it was finished%s.' % (' (%s)' % plain(end, 40) if end.lower() not in ('error', 'unknown', 'other', 'null') else ', because of an error'))
        if not said and not (think and mused) and limit >= 1000: raise fail('The model used the whole answer for its reasoning. Ask a narrower question, or choose another model.' if mused else 'NAME sent an empty answer. Try again, or choose another model.')
        done = Step('', last.get('tokens') or n, speed(), last.get('read') or 0); done.cut = end == 'length'
        yield done


_yes = {}   # what came through the pipe of this one worker: where to, the key, and for what the owner said yes


def allow(grant, check=None):
    """Opens the way for one answer. `check` looks into the history again before every single request (outgoing.before). Without both no
    worker sends anything."""
    _yes.clear(); _yes.update(grant, check=check)


class Model(Told):
    """What qwen.py gives a worker. The program is asked first whether it still has this model: only then a conversation is sent."""
    def __init__(self, entry):
        bad = trouble(entry)
        if os.environ.get('HARBOR_CASE') or os.environ.get('HARBOR_KNOWLEDGE') == '1': raise ServerError(PRIVATE)
        if bad: raise ServerError(bad)
        if [_yes.get(k) for k in ('runtime', 'address', 'model')] != [entry['runtime'], entry['address'], entry['model']]: raise ServerError('Nothing was sent. Only an answer in a chat goes to %s.' % KINDS[entry['runtime']]['name'])
        self.link = link(entry['runtime'], entry['address'], _yes.get('token') or ''); self.entry = dict(entry, **self.link.look(entry['model'])); self.reasons = self.entry['reasons']

    sees = False   # pictures are not sent

    def close(self): pass   # the model is in the other program

    def room(self, limit):
        """Tokens a conversation and its answer may have together, as far as the program says it, or 0: what Ollama is asked for at most (window()), and what LM Studio has loaded."""
        return min(WINDOW, self.entry.get('context') or WINDOW) if self.entry['runtime'] == 'ollama' else self.entry.get('loaded') or 0

    def count(self, messages, think=False): return careful(messages)   # an estimate: neither program counts without answering

    def stream(self, messages, limit, temperature=0.0, think=False, images=()):
        if images: raise ServerError('Pictures are not sent to other programs. Choose a model on this Mac that reads pictures in Preferences, Models.')
        import outgoing; outgoing.before(_yes, self.entry, [m['content'] for m in messages])
        limit, think = int(limit), bool(think); yield from self.told(self.link.steps(self.entry, messages, limit, float(temperature), think, self.extra(think)), limit, think, self.link.fail, LOST)


PRIVATE = 'Legal cases, Knowledge, live voice and coding tasks are answered only by models DENBOX AI runs itself: another program can keep a conversation or pass it on. Choose such a model in Preferences, Models.'


class Inline:
    """Reasoning that a program leaves in the text, as <think>…</think> at its start, is told apart from the answer."""
    def __init__(self): self.state, self.kept = 'start', ''

    def __call__(self, text, last):
        """(reasoning, text) of a step; a mark that may be cut in two is held back until the next one."""
        if self.state == 'text': return '', text
        self.kept += text; t = self.kept.lstrip()
        if self.state == 'start':
            if not last and len(t) < 7 and '<think>'.startswith(t): return '', ''
            if not t.startswith('<think>'): self.state = 'text'; out, self.kept = self.kept, ''; return '', out
            self.state, self.kept = 'inside', t[7:]
        thought, mark, rest = self.kept.partition('</think>')
        if mark: self.state, self.kept = 'text', ''; return thought, rest.lstrip()
        if last: self.kept = ''; return thought, ''
        self.kept = thought[-7:]; return thought[:-7], ''
