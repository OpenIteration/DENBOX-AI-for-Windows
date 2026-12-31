"""Cloud answers through Hugging Face Inference Providers, used only when the owner chose a cloud model.

Endpoint (OpenAI-compatible, documented at huggingface.co/docs/inference-providers/tasks/chat-completion):
  POST https://router.huggingface.co/v1/chat/completions   with  Authorization: Bearer <the owner's own token>
The token comes from the macOS Keychain through the app and a pipe to this one worker: never from a file, an environment or an
argument. Only text is sent, and only the text the owner saw and said yes to for this one answer (outgoing.py): without that
yes, `allow` was not called and nothing is sent, whichever worker asks. Pictures are not sent.
"""
import http.client, json, os, pathlib, runpy, ssl, urllib.error, urllib.request
import outgoing, redact, servers

FLIGHT = runpy.run_path(str(pathlib.Path(__file__).with_name('flight.py')))['shared']()
ONLINE = __import__('runpy').run_path(str(__import__('pathlib').Path(__file__).with_name('online.py')))   # what to say when there is no internet
ROUTER = 'https://router.huggingface.co/v1/chat/completions'
MOST = 4096   # tokens of one answer, what the model thinks included: they are paid by the owner
CUT = 'Going online was switched off, so the connection to the provider was ended in the middle of the answer.'
LOST = 'The connection to the provider was lost in the middle of the answer. Check your internet connection and try again.'


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """The token must reach only the router: a redirect is refused instead of followed."""
    def redirect_request(self, *a, **k): return None


_open = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=ssl.create_default_context())).open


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
        r = _open(req, timeout=120); FLIGHT.hold(go, r, lambda r: r.fp.raw._sock); go.check(); return r
    except FLIGHT.Grounded as e: r.close(); raise CloudError(str(e))
    except urllib.error.HTTPError as e:
        go.close(); detail = e.read(400).decode('utf-8', 'replace')
        raise CloudError({401: 'Hugging Face did not accept your token. Check it in Preferences, Models.',
                          402: 'Your Hugging Face account has no credit left for this provider. Add credit on huggingface.co or choose a model on this Mac.',
                          403: 'Your token is not allowed to use Inference Providers, or this model needs access approval.',
                          404: 'This model is not available from any inference provider right now.',
                          429: 'The provider is limiting requests. Wait a moment and try again.'}.get(e.code, 'The provider answered %d: %s' % (e.code, redact.redact(detail.replace(token, '[removed]'))[:160])))
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        go.close(); raise CloudError(str(FLIGHT.Grounded('D1')) if go.cut else ONLINE['why']('The connection to Hugging Face failed, so no answer arrived. Check your connection and try again.'))


class Model(servers.Told):
    def __init__(self, a):
        self.model = a['model']; self.token = _yes.get('token')
        if os.environ.get('HARBOR_CASE'): raise CloudError('Legal cases stay on this Mac, so nothing was sent to the cloud model.')
        if os.environ.get('HARBOR_KNOWLEDGE'): raise CloudError('Knowledge answers stay on this Mac, so nothing was sent to the cloud model.')
        if _yes.get('model') != self.model: raise CloudError('Nothing was sent. A cloud answer needs your yes after you have seen what would be sent to this model.')
        if not self.token: raise CloudError('No Hugging Face token is stored. Add one in Preferences, Models.')

    sees = False   # pictures are never sent

    def close(self): pass

    def room(self, limit): return 0   # how much a hosted model can hold is not known here

    def stream(self, messages, limit, temperature=0.0, think=False, images=()):
        if images: raise CloudError('Pictures are not sent to a cloud model.')
        outgoing.before(_yes, dict(runtime='cloud', model=self.model), [_text(m['content']) for m in messages])
        yield from self.told(self.steps(messages, min(limit + self.extra(think), MOST), temperature), limit, think, lambda text: CloudError(text.replace('NAME', 'The provider')), LOST)

    def steps(self, messages, limit, temperature):
        """(reasoning, text, why it ended or None, numbers) for each step, as in servers.py."""
        words = servers.words; why, done = None, False
        with request(self.model, messages, limit, temperature, self.token) as r:
            try:
                for raw in r:
                    line = raw.decode('utf-8', 'replace').strip(); data = line[5:].strip() if line.startswith('data:') else ''
                    if data == '[DONE]': done = True; break
                    try: v = json.loads(data)
                    except (ValueError, RecursionError): continue
                    if not isinstance(v, dict): continue
                    if v.get('error'):
                        e = v['error']; e = e.get('message') if isinstance(e, dict) else e
                        raise CloudError('The provider ended the answer with an error: ' + redact.redact(servers.plain(e or 'no reason was given', 400).replace(self.token, '[removed]'))[:160])
                    c = v['choices'][0] if isinstance(v.get('choices'), list) and v['choices'] and isinstance(v['choices'][0], dict) else {}
                    d = c['delta'] if isinstance(c.get('delta'), dict) else {}; why = words(c.get('finish_reason')) or why
                    yield words(d.get('reasoning_content')) or words(d.get('reasoning')), words(d.get('content')), None, {}
            except (OSError, http.client.HTTPException): raise CloudError(CUT if FLIGHT.was_cut(r) else LOST)
            if FLIGHT.was_cut(r) and not done: raise CloudError(CUT)
        if done or why: yield '', '', why or 'stop', {}
