"""Cloud answers through Hugging Face Inference Providers, used only when the owner chose a cloud model.

Endpoint (OpenAI-compatible, documented at huggingface.co/docs/inference-providers/tasks/chat-completion):
  POST https://router.huggingface.co/v1/chat/completions   with  Authorization: Bearer <the owner's own token>
The token comes from the macOS Keychain through the app and a pipe to this one worker: never from a file, an environment or an
argument. Only text is sent, and only the text the owner saw and said yes to for this one answer (outgoing.py): without that
yes, `allow` was not called and nothing is sent, whichever worker asks. Pictures are not sent.
"""
import http.client, json, os, pathlib, re, runpy, ssl, urllib.error, urllib.request
import outgoing, redact, servers

FLIGHT = runpy.run_path(str(pathlib.Path(__file__).with_name('flight.py')))['shared']()
ONLINE = __import__('runpy').run_path(str(__import__('pathlib').Path(__file__).with_name('online.py')))   # what to say when there is no internet
ROUTER = 'https://router.huggingface.co/v1/chat/completions'
MOST = 4096   # tokens of one answer, what the model thinks included: they are paid by the owner
WAIT = 460    # seconds until something comes, as for Ollama and LM Studio: a large model that has to be loaded, or thinks without showing it, is silent for minutes
SLOW = 'The provider took too long to answer. Your internet connection was fine. The request had arrived there, so it may already have been charged. Try again later, or choose another model.'
STUCK = 'The provider sent nothing more for several minutes, so the answer was ended here. Your internet connection was fine. The request may have been charged.'
ODD = 'Something other than the provider answered, for example the sign-in page of a Wi-Fi network. Open a web page to see whether you have to sign in, then try again.'
LONG = 'This chat is too long for this model. Start a new chat, or send less text or fewer files at once.'
CUT = 'Going online was switched off, so the connection to the provider was ended in the middle of the answer.'
LOST = 'The connection to the provider was lost in the middle of the answer. Check your internet connection and try again.'


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """The token must reach only the router: a redirect is refused instead of followed."""
    def redirect_request(self, *a, **k): return None


class _Patient(http.client.HTTPSConnection):
    """A connection has to come about soon; the answer on it may take minutes."""
    def connect(self): most, self.timeout = self.timeout, 30; super().connect(); self.sock.settimeout(most)


class _Https(urllib.request.HTTPSHandler):
    def https_open(self, req): return self.do_open(_Patient, req, context=self._context)


_open = urllib.request.build_opener(_NoRedirect, _Https(context=ssl.create_default_context())).open


def reason(v):
    """The sentence in an error that a provider sent as JSON, or ''."""
    e = v
    for _ in range(3):
        if not isinstance(e, dict): break
        e = next((e[k] for k in ('error', 'message', 'detail') if e.get(k)), None)
    return e if isinstance(e, str) else ''


def refusal(code, v, token):
    """What went wrong, in words for the owner. v: the JSON that came with it, if it was any. Page code and system words are never shown."""
    said = redact.redact(servers.plain(reason(v), 400).replace(token, '[removed]'))[:200].strip()
    if re.search(r'context[_ ](length|size|window)|too many tokens|(prompt|input|request) is too long|maximum (context|number of) ', said, re.I) or code == 413: return LONG
    known = {401: 'Hugging Face did not accept your token. Check it in Preferences, Models.',
             402: 'Your Hugging Face account has no credit left for this provider. Add credit on huggingface.co or choose a model on this Mac.',
             403: 'Your token is not allowed to use Inference Providers, or this model needs access approval.',
             404: 'This model is not available from any inference provider right now.', 408: SLOW, 504: SLOW,
             429: 'The provider is limiting requests. Wait a moment and try again.',
             503: 'The model is still being loaded at the provider, or the provider is busy. Try again in a few minutes.'}.get(code)
    if known: return known
    if re.search(r'exceeded your (monthly|included)|\bcredits?\b.{0,40}(exceeded|exhausted|left|limit|insufficient)|insufficient.{0,20}(credit|balance|funds)', said, re.I): return refusal(402, None, token)
    if 300 <= code < 400: return ODD
    if code >= 500: return 'The provider has a problem at the moment, so no answer came. Try again later, or choose another model.' + (' It said: “%s”' % said if said else '')
    return 'The provider refused this: “%s”' % said if said else 'The provider refused this without saying why (code %d). Try again later, or choose another model.' % code


class CloudError(Exception):
    pass


def _text(content):
    if isinstance(content, str): return content
    return '\n'.join(p.get('text', '') for p in content if isinstance(p, dict) and p.get('type') == 'text')


_yes = {}   # what the owner allowed for this one worker


def allow(grant, mark, check=None):
    """Opens the way for one answer. `mark` is computed by the worker from what it is about to send; `check` looks into the history again
    before every single request (outgoing.before)."""
    if not isinstance(grant, dict) or grant.get('mark') != mark:
        raise CloudError('What would be sent is not what you were shown, so nothing was sent. Send the message again to see it.')
    _yes.clear(); _yes.update(grant, check=check)


def request(model, messages, limit, temperature, token, stream=True):
    body = json.dumps(dict(model=model, messages=[dict(role=m['role'], content=_text(m['content'])) for m in messages],
                           max_tokens=int(limit), temperature=float(temperature), stream=stream)).encode()
    req = urllib.request.Request(ROUTER, data=body, method='POST',
                                 headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json', 'User-Agent': 'DENBOX-AI/1.0'})
    try: go = FLIGHT.out('D1', to=ROUTER)
    except FLIGHT.Grounded as e: raise CloudError(str(e))
    try:
        r = _open(req, timeout=WAIT); FLIGHT.hold(go, r, lambda r: r.fp.raw._sock); go.check(); return r
    except FLIGHT.Grounded as e: r.close(); raise CloudError(str(e))
    except urllib.error.HTTPError as e:
        go.close(); v = None
        try: v = json.loads(e.read(65536))
        except (OSError, http.client.HTTPException, ValueError, RecursionError): pass   # the code alone says enough
        raise CloudError(refusal(e.code, v, token))
    except TimeoutError: go.close(); raise CloudError(str(FLIGHT.Grounded('D1')) if go.cut else SLOW)   # it was connected and the request was sent: a connection that does not come about is an URLError
    except http.client.HTTPException as e: go.close(); raise CloudError(str(FLIGHT.Grounded('D1')) if go.cut else ONLINE['why']('The connection to Hugging Face failed, so no answer arrived. Check your connection and try again.') if isinstance(e, http.client.RemoteDisconnected) else ODD)
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        go.close(); raise CloudError(str(FLIGHT.Grounded('D1')) if go.cut else ONLINE['why']('The connection to Hugging Face failed, so no answer arrived. Check your connection and try again.'))


THOUGHT = 'This model thinks before each answer, and that used up all the room for one answer. DENBOX AI has noted this and gives it more room from now on, so another try can work. Each try can be charged.'
TIRED = 'This model thinks before each answer, and this time that used up even the larger room it gets. The same question will probably end the same way, and each try can be charged. Ask a narrower question, or choose another model.'


class Model(servers.Told):
    def __init__(self, a):
        self.model = a['model']; self.token = _yes.get('token')
        if os.environ.get('HARBOR_CASE'): raise CloudError('Legal cases stay on this Mac, so nothing was sent to the cloud model.')
        if os.environ.get('HARBOR_KNOWLEDGE'): raise CloudError('Knowledge answers stay on this Mac, so nothing was sent to the cloud model.')
        if _yes.get('model') != self.model: raise CloudError('Nothing was sent. A cloud answer needs your yes after you have seen what would be sent to this model.')
        if not self.token: raise CloudError('No Hugging Face token is stored. Add one in Preferences, Models.')

        self.reasons = self.known = self.model in servers.thinkers()

    sees = False   # pictures are never sent

    def close(self): pass

    def room(self, limit): return 0   # how much a hosted model can hold is not known here

    def stream(self, messages, limit, temperature=0.0, think=False, images=()):
        if images: raise CloudError('Pictures are not sent to a cloud model.')
        outgoing.before(_yes, dict(runtime='cloud', model=self.model), [_text(m['content']) for m in messages])
        most = min(limit + self.extra(think), MOST + servers.EXTRA * self.known); spoken = False   # a model that thinks gets the room for it, from the first request on
        def fail(text): return CloudError((TIRED if self.known else THOUGHT) if text.startswith('The model used the whole answer') else text.replace('NAME', 'The provider'))
        try:
            for r in self.told(self.steps(messages, most, temperature), limit, think, fail, LOST): spoken = spoken or '</think>' in r.text; yield r
            if think and getattr(r, 'cut', False) and not spoken: self.reasons = True; raise CloudError(TIRED if self.known else THOUGHT)
        finally: self.remember()

    def remember(self):
        if not self.reasons or self.model in servers.thinkers(): return
        try: servers.THINKS.write_text(json.dumps([*servers.thinkers()[-99:], self.model]))
        except OSError: pass   # then it is seen again

    def steps(self, messages, limit, temperature):
        """(reasoning, text, why it ended or None, numbers) for each step, as in servers.py."""
        words = servers.words; why, done, other = None, False, b''
        with request(self.model, messages, limit, temperature, self.token) as r:
            try:
                for raw in r:
                    line = raw.decode('utf-8', 'replace').strip(); data = line[5:].strip() if line.startswith('data:') else ''
                    if line and not data and not re.match(r'(data|event|id|retry)?:|(event|id|retry)$', line) and len(other) < 4 << 20: other += raw   # no stream: an error, a whole answer, or somebody else's page
                    if data == '[DONE]': done = True; break
                    try: v = json.loads(data)
                    except (ValueError, RecursionError): continue
                    if not isinstance(v, dict): continue
                    if v.get('error'): raise CloudError(self.ended(v))
                    c = v['choices'][0] if isinstance(v.get('choices'), list) and v['choices'] and isinstance(v['choices'][0], dict) else {}
                    d = c['delta'] if isinstance(c.get('delta'), dict) else {}; why = words(c.get('finish_reason')) or why
                    yield words(d.get('reasoning_content')) or words(d.get('reasoning')), words(d.get('content')), None, {}
            except TimeoutError: raise CloudError(CUT if FLIGHT.was_cut(r) else STUCK)
            except (OSError, http.client.HTTPException): raise CloudError(CUT if FLIGHT.was_cut(r) else LOST)
            if FLIGHT.was_cut(r) and not done: raise CloudError(CUT)
        if other.strip() and not done and not why:
            try: v = json.loads(other)
            except (ValueError, RecursionError): v = None
            if not isinstance(v, dict): raise CloudError(ODD if b'<' in other[:200] else LOST)
            if v.get('error') or not isinstance(v.get('choices'), list): raise CloudError(self.ended(v))
            c = v['choices'][0] if v['choices'] and isinstance(v['choices'][0], dict) else {}; d = c['message'] if isinstance(c.get('message'), dict) else {}; why = words(c.get('finish_reason')) or 'stop'
            yield words(d.get('reasoning_content')) or words(d.get('reasoning')), words(d.get('content')), None, {}
        if done or why: yield '', '', why or 'stop', {}

    def ended(self, v):
        """Why a stream was ended with an error, in words."""
        e = v.get('error'); code = e.get('code') if isinstance(e, dict) else v.get('code'); code = int(code) if str(code).isdigit() else 0
        return refusal(code, v, self.token) if code >= 300 or not reason(v) else re.sub(r'^The provider refused this: ', 'The provider ended the answer with an error: ', refusal(400, v, self.token))
