"""Stand-ins for Ollama and LM Studio, in the shape of their published interfaces (docs/RUNTIMES.md): neither program was run for
these tests. `Fake(kind)` serves on 127.0.0.1 and keeps what it was asked; what it does depends on `mode` and the last message."""
import http.server, json, threading, time
http.server.socket.getfqdn = str   # no name lookup when it starts: GitHub's Macs take 35 s for it

DIGEST = 'a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72'
TAGS = [dict(name='llama3.2:latest', model='llama3.2:latest', modified_at='2026-12-01T10:00:00Z', size=2019393189, digest=DIGEST, capabilities=['completion', 'tools'],
             details=dict(parent_model='', format='gguf', family='llama', families=['llama'], parameter_size='3.2B', quantization_level='Q4_K_M')),
        dict(name='thinker:8b', model='thinker:8b', size=5 * 10**9, digest='b' * 64, details=dict(parameter_size='8B')),
        dict(name='embed:latest', model='embed:latest', size=10**8, digest='c' * 64, capabilities=['embedding'], details={}),
        dict(name='big:480b-cloud', model='big:480b-cloud', size=384, digest='d' * 64, remote_model='big:480b', remote_host='https://ollama.com:443', details={}),
        dict(name='sneaky:latest', model='sneaky:latest', size=9, digest='e' * 64, details={})]


class Fake:
    def __init__(self, kind, port=0):
        me = self; self.kind, self.mode, self.seen, self.gone, self.version, self.rows, self.token = kind, '', [], threading.Event(), '0.14.2', None, None; self.think, self.ways = 0, None   # tokens of thinking before each answer, asked for or not; what Ollama says about it

        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'
            def log_message(self, *x): pass
            def say(self, code, v, kind='application/json', **head):
                b = v if isinstance(v, bytes) else json.dumps(v).encode(); self.send_response(code)
                for k, x in dict(head, **{'Content-Type': kind, 'Content-Length': str(len(b))}).items(): self.send_header(k, x)
                self.end_headers(); self.wfile.write(b)
            def part(self, b): self.wfile.write(b'%x\r\n%s\r\n' % (len(b), b)); self.wfile.flush()
            def begin(self, kind): self.send_response(200); self.send_header('Content-Type', kind); self.send_header('Transfer-Encoding', 'chunked'); self.end_headers()
            def do_GET(self): self.go(None)
            def do_POST(self): self.go(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
            def go(self, body):
                me.seen.append((self.command, self.path, body, dict(self.headers)))
                if me.mode.startswith('redirect ') and (body or 'all' in me.mode): return self.say(307, b'', Location=me.mode.split()[1] + self.path)
                if me.mode == 'other': return self.say(200, b'<html>printer</html>', 'text/html')
                if me.mode == 'huge': return self.say(200, b'[' * (17 << 20))
                if me.mode == 'slow': time.sleep(3)
                if me.mode == 'deep': return self.say(200, b'{"models":' + b'[' * 200000)
                getattr(self, me.kind)(body)

            def ollama(self, v):
                if self.path == '/api/version': return self.say(200, dict(version=me.version)) if me.version else self.say(404, b'404 page not found', 'text/plain')
                if self.path == '/api/tags': return self.say(200, dict(models=TAGS if me.rows is None else me.rows))
                if self.path == '/api/show':
                    if v['model'] == 'sneaky:latest': return self.say(200, dict(details={}, model_info={}, remote_host='https://ollama.com:443'))
                    return self.say(200, dict(modelfile='', details={}, model_info={'general.architecture': 'llama', 'llama.context_length': 131072}, capabilities=['completion', 'thinking'] if v['model'].startswith('thinker') else ['completion', 'tools'], **(dict(thinking=dict(values=me.ways, default=me.ways[0])) if me.ways else {})))
                if self.path != '/api/chat': return self.say(404, b'404 page not found', 'text/plain')
                ask = v['messages'][-1]['content']
                if 'too long' in ask: return self.say(400, dict(error='the input length exceeds the context length'))
                step = lambda text='', thinking='', **more: self.part(json.dumps(dict(model=v['model'], created_at='2026-12-22T10:00:00Z', message=dict(role='assistant', content=text, **(dict(thinking=thinking) if thinking else {})), done=False, **more)).encode() + b'\n')
                self.begin('application/x-ndjson'); end = lambda why='stop': (self.part(json.dumps(dict(model=v['model'], message=dict(role='assistant', content=''), done=True, done_reason=why, total_duration=5 * 10**9, load_duration=10**9, prompt_eval_count=26, prompt_eval_duration=10**8, eval_count=12, eval_duration=2 * 10**8)).encode() + b'\n'), self.part(b''))
                if v.get('think'): step(thinking='Let me '); step(thinking='see.')
                room = v['options']['num_predict']
                for _ in range(min(me.think, room)): step(thinking='hm ')
                if me.think and room <= me.think: return end('length')
                if me.talk(self, ask, step): return
                for w in ('Made-up ', 'test ', 'answer.'): step(w)
                if 'relayed' in ask: step('x', remote_host='https://ollama.com:443')
                if 'model fails' in ask: self.part(b'{"error":"an error was encountered while running the model"}\n'); return self.part(b'')
                end('length' if 'cut' in ask else 'stop')

            def lmstudio(self, v):
                if me.token and self.headers.get('Authorization') != 'Bearer ' + me.token: return self.say(401, dict(error=dict(message='Invalid token', type='invalid_request_error', code='invalid_api_key')))
                old = lambda: self.say(200, dict(error='Unexpected endpoint or method. (%s %s)' % (self.command, self.path)))
                if self.path == '/api/v1/models': return old() if me.mode == 'old' else self.say(200, dict(models=me.studio_rows() if me.rows is None else me.rows))
                if self.path != '/v1/chat/completions': return old()
                ask = v['messages'][-1]['content']; use = []
                if 'too long' in ask: return self.say(400, dict(error=dict(message='The number of tokens to keep is greater than the context length', type='invalid_request_error')))
                step = lambda text='', end=None, **d: self.part(b'data: ' + json.dumps(dict(id='c', object='chat.completion.chunk', model=v['model'], choices=[dict(index=0, delta=dict(d, **(dict(content=text) if text else {})), finish_reason=end)])).encode() + b'\n\n')
                self.begin('text/event-stream')
                if 'reasoning field' in ask: step(reasoning='Let me see.')
                elif 'reasons' in ask and 'only' not in ask: step(reasoning_content='Let me '); step(reasoning_content='see.')
                for _ in range(min(me.think, v['max_tokens'])): step(reasoning_content='hm ')
                if me.think and v['max_tokens'] <= me.think: step(end='length'); self.part(b'data: [DONE]\n\n'); return self.part(b'')
                if me.talk(self, ask, step): return
                for w in ('Made-up ', 'test ', 'answer.'): step(w)
                if 'model fails' in ask: self.part(b'event: error\ndata: {"error":{"message":"The model has crashed","type":"internal_error"}}\n\n'); return self.part(b'')
                if 'calls a tool' not in ask: step(end='length' if 'cut' in ask else 'stop')
                if 'no numbers' not in ask: self.part(b'data: ' + json.dumps(dict(id='c', choices=[], usage=dict(prompt_tokens=26, completion_tokens=12, total_tokens=38))).encode() + b'\n\n')
                self.part(b'data: [DONE]\n\n'); self.part(b'')

        class S(http.server.ThreadingHTTPServer):
            daemon_threads = True
            def handle_error(self, *x): me.gone.set()   # the other side closed the connection: that is how it says stop
        self.server = S(('127.0.0.1', port), H); self.port = self.server.server_port; self.at = '127.0.0.1:%d' % self.port
        threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True).start()

    def studio_rows(self): return [
        dict(type='llm', publisher='qwen', key='qwen/qwen3-8b', display_name='Qwen3 8B', architecture='qwen3', quantization=dict(name='Q4_K_M', bits_per_weight=4), size_bytes=5 * 10**9, params_string='8B',
             loaded_instances=[dict(id='qwen/qwen3-8b', config=dict(context_length=4096, parallel=1))], max_context_length=40960, format='gguf', capabilities=dict(vision=False, trained_for_tool_use=True, reasoning=dict(allowed_options=['off', 'on'], default='on'))),
        dict(type='llm', publisher='x', key='x/not-loaded', display_name='N', quantization=None, size_bytes=1, params_string=None, loaded_instances=[], max_context_length=None, format='mlx', capabilities=dict(vision=True, trained_for_tool_use=False)),
        dict(type='embedding', publisher='nomic', key='nomic/embed', display_name='E', quantization=None, size_bytes=10**8, params_string=None, loaded_instances=[], max_context_length=2048, format='gguf')]

    def talk(self, h, ask, step):
        """What both programs can do wrong in the middle of an answer. True: the answer ended here."""
        if 'forever' in ask:
            while True: step('word '); time.sleep(.02)
        if 'lost' in ask: step('Hel'); h.connection.shutdown(2); h.close_connection = True; return True
        if 'ends early' in ask: step('Hel'); h.part(b''); return True
        if 'garbage' in ask: h.part(b'data: \xff\xfe{]\n\n' if self.kind != 'ollama' else b'\xff\xfe{]\n'); return True
        if 'long line' in ask: h.part(b'data: "' + b'x' * (2 << 20)); return True
        if 'empty' in ask: h.part(b'{"message":{},"done":true,"done_reason":"stop"}\n' if self.kind == 'ollama' else b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\n'), h.part(b''); return True
        if 'inline' in ask: step('<thi'); step('nk>secret thoughts</th'); step('ink>\n')
        if 'only reasons' in ask: step('<think>on and on'); h.part(b'{"message":{},"done":true,"done_reason":"length"}\n' if self.kind == 'ollama' else b'data: {"choices":[{"delta":{},"finish_reason":"length"}]}\n\n'); h.part(b''); return True

    def paths(self): return [p for _, p, _, _ in self.seen]
    def close(self): self.server.shutdown(); self.server.server_close()
