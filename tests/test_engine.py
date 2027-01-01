"""service/engine.py with a stand-in for the server: a small program that speaks as llama-server does, but has no model. What a real
model does is only tried where a real one runs (engines/answer.py); a pass here says nothing about that."""
import collections, json, os, pathlib, sys, tempfile, threading, time, unittest, unittest.mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'service'), str(ROOT / 'engines')]
import engine

STAND_IN = r'''
import http.server, json, os, pathlib, sys, time
if "slow" in sys.argv[2]: time.sleep(60)
if "odd" in sys.argv[2]:
    print("gguf_init_from_file: C:\\Users\\somebody\\models\\odd.gguf has no magic", file=sys.stderr); sys.exit(1)
notes = pathlib.Path("notes.txt")
def note(**x): notes.open("a", encoding="utf-8").write(json.dumps(x) + "\n")
note(arguments=sys.argv, names=sorted(os.environ), key=os.environ["LLAMA_API_KEY"], folder=os.getcwd())
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        note(path=self.path, allowed=self.headers["Authorization"] == "Bearer " + os.environ["LLAMA_API_KEY"], body=body)
        said = body["messages"][-1]["content"]
        if said == "long":
            self.send_response(400); self.end_headers()
            return self.wfile.write(json.dumps(dict(error=dict(message="too long", type="exceed_context_size_error"))).encode())
        self.send_response(200); self.end_headers()
        def say(n, reason=None, **delta): self.wfile.write(b"data: " + json.dumps(dict(choices=[dict(delta=delta, finish_reason=reason)], timings=dict(predicted_n=n, predicted_per_second=20.0, prompt_n=5, cache_n=2)), ensure_ascii=False).encode() + b"\n\n"); self.wfile.flush()
        say(1, reasoning_content="hm")
        if said == "reads":
            for done, ms in (0, 0), (64, 4000), (100, 6000): self.wfile.write(b"data: " + json.dumps(dict(choices=[dict(delta=dict(role="assistant", content=None))], prompt_progress=dict(total=100, cache=10, processed=max(10, done), time_ms=ms))).encode() + b"\n\n")
        if said == "crash": say(2, content="half"); os._exit(3)
        if said == "half": return say(2, content="half")
        if said == "endless":
            try:
                for n in range(2, 6000): say(n, content="x"); time.sleep(.01)
            except OSError: note(hung_up=n)
            return
        for n, word in enumerate(("Grüße ", "🙂", " end"), 2): say(n, content=word)
        say(4, reason="length" if body["max_tokens"] == 4 else "stop"); self.wfile.write(b"data: [DONE]\n\n")
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
print("starting\nmain: server is listening on http://127.0.0.1:%d" % server.server_port, file=sys.stderr, flush=True)
server.serve_forever()
'''


class Engine(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix='denbox tést '); self.addCleanup(t.cleanup)
        self.dir = pathlib.Path(t.name).resolve()
        (self.dir / engine.PROGRAM).write_text(STAND_IN, 'utf-8')
        for n in ('model', 'odd', 'slow'): (self.dir / f'{n}.gguf').write_bytes(b'')

    def model(self, name='model'):
        class Here(engine.Model):   # the same start, only that Python runs the stand-in
            def command(self): return [sys.executable, '-I', '-B', '-X', 'utf8', *super().command()]
        m = Here(self.dir, self.dir / f'{name}.gguf'); self.addCleanup(m.close)
        return m

    def notes(self): return [json.loads(l) for l in (self.dir / 'notes.txt').read_text('utf-8').splitlines()]
    def ask(self, m, text, limit=100, **more): return list(m.stream([dict(role='user', content=text)], limit, **more))

    def test_an_adapter(self):
        """It is named only when there is one, so that nothing changes for the model of the person."""
        self.assertNotIn('--lora', engine.Model(self.dir, 'm.gguf').command()); c = engine.Model(self.dir, 'm.gguf', adapter=self.dir / 'a.gguf').command(); self.assertEqual(c[c.index('--lora') + 1], str(self.dir / 'a.gguf'))

    def test_an_answer(self):
        with unittest.mock.patch.dict(os.environ, DENBOX_SECRET='1', GGML_BACKEND_PATH='x', LLAMA_ARG_HOST='0.0.0.0'), self.model() as m:
            steps = self.ask(m, 'hello')
            self.assertEqual([s.text for s in steps], ['Grüße ', '🙂', ' end', ''])
            self.assertEqual(steps[-1], engine.Step('', False, 4, 20.0, 7, False))
            self.assertEqual([(s.text, s.thought) for s in self.ask(m, 'hello', think=True)][:2], [('hm', True), ('Grüße ', False)])
            self.assertTrue(self.ask(m, 'hello', limit=4)[-1].cut)
            self.ask(m, 'hello', schema=dict(type='object'))
            self.assertEqual([s for s in self.ask(m, 'reads', vary=.9, goes_on=True) if s.total], [engine.Step('', False, 10, 0.0, 10, False, 100), engine.Step('', False, 10, 13.5, 64, False, 100)])   # the last one is the beginning of the answer
            with self.assertRaisesRegex(engine.EngineError, 'too long for the model.* 2700 words'): self.ask(m, 'long')
            server = m.server
        self.assertIsNotNone(server.poll())
        start, first = self.notes()[:2]
        self.assertEqual(start['folder'], str(self.dir)); self.assertGreater(len(start['key']), 40)
        for secret in (start['key'], 'hello'): self.assertNotIn(secret, ' '.join(start['arguments']))
        self.assertEqual(start['arguments'][3:7], ['--host', '127.0.0.1', '--port', '0'])
        self.assertIn('--load-mode none ', ' '.join(start['arguments']))   # the estimate of memory.py counts the weights once
        self.assertLessEqual({n.upper() for n in start['names']}, {n.upper() for n in engine.KEPT} | {'LLAMA_API_KEY', 'LC_CTYPE', '__CF_USER_TEXT_ENCODING'})   # the last two: Python and macOS themselves
        sent = [n['body'] for n in self.notes() if 'body' in n]; self.assertEqual([(b['temperature'], b['n_cache_reuse'], b['return_progress']) for b in (sent[0], sent[-2])], [(0.0, 0, True), (.9, engine.KEEP, True)])
        self.assertEqual([b.get('response_format') for b in sent[2:4]], [None, dict(type='json_schema', json_schema=dict(schema=dict(type='object')))])
        self.assertIn('--batch-size 64 --ubatch-size 64 ', ' '.join(start['arguments']))   # after so many tokens the engine says how far it is, and hears Stop
        self.assertTrue(first['allowed']); self.assertEqual(first['body']['chat_template_kwargs'], dict(enable_thinking=False))

    def test_stopping_an_answer_keeps_the_model(self):
        with self.model() as m:
            for early in (False, True):
                answer, got = threading.Event(), []
                if early: m.stop(answer)
                with self.assertRaises(engine.Stopped):
                    for step in m.stream([dict(role='user', content='endless')], 9999, answer):
                        got.append(step.text)
                        if len(got) == 5: threading.Thread(target=m.stop, args=(answer,)).start()
                self.assertEqual(bool(got), not early); self.assertLess(len(got), 100)
            for _ in range(100):
                if hung_up := [n for n in self.notes() if 'hung_up' in n]: break
                time.sleep(.05)
            self.assertEqual(len(hung_up), 1)   # the server noticed and writes no more
            self.assertEqual(self.ask(m, 'hello')[2].text, ' end')
            steps = m.stream([dict(role='user', content='endless')], 9999); next(steps); steps.close()   # nobody reads on
            self.assertEqual(self.ask(m, 'hello')[2].text, ' end')

    def test_closing_ends_everything_at_once(self):
        m, began = self.model('slow'), time.monotonic()
        other = threading.Timer(.5, m.close); other.start()
        with self.assertRaises(engine.Stopped): m.start()   # while it loads
        self.assertIsNotNone(m.server.poll()); other.join()
        with self.assertRaises(engine.Stopped): m.start()   # closed is closed
        m = self.model(); m.start(); steps = m.stream([dict(role='user', content='endless')], 9999); next(steps)
        other = threading.Timer(.2, m.close); other.start()
        with self.assertRaises(engine.Stopped):   # while it answers
            for _ in steps: pass
        self.assertIsNotNone(m.server.poll()); other.join(); self.assertLess(time.monotonic() - began, 20)

    def test_stopped_means_ended(self):
        # As seen on Windows: the output and the connections of a killed program close a moment before the program has ended.
        class Late:
            def __init__(self, real): self.real, self.stderr, self.pid, self.code = real, real.stderr, real.pid, None
            def poll(self): return self.code
            def kill(self): self.real.kill()
            def wait(self): self.real.wait(); time.sleep(.3); self.code = 1; return 1
        def late(name):
            m = self.model(name); begin = m.begin
            m.begin = lambda env: Late(begin(env))
            return m
        def closes(m, call):
            other = threading.Timer(.5, m.close); other.start()
            with self.assertRaises(engine.Stopped): call()
            self.assertEqual(m.server.poll(), 1); other.join()
        m = late('slow'); closes(m, m.start)   # while it loads
        m = late('model'); m.start(); steps = m.stream([dict(role='user', content='endless')], 9999); next(steps)
        closes(m, lambda: collections.deque(steps))   # while it answers
        def later(m): m.server.real.wait(); self.ask(m, 'hello')   # nobody listens there any more
        for call in (engine.Model.start, lambda m: self.ask(m, 'hello'), later):   # a new start or a new question while it ends
            m = late('model'); m.start(); other = threading.Thread(target=m.close); other.start()
            while not m.closed: time.sleep(.001)
            with self.assertRaises(engine.Stopped): call(m)
            self.assertEqual(m.server.poll(), 1); other.join()

    def test_what_goes_wrong(self):
        with self.assertRaises(engine.EngineError) as e, self.model('odd'): pass
        self.assertEqual(str(e.exception), 'The model engine could not load this model (odd.gguf has no magic).')
        with self.assertRaisesRegex(engine.EngineError, 'not where it was'), self.model('gone'): pass
        for how in ('half', 'crash'):
            with self.model() as m, self.assertRaisesRegex(engine.EngineError, 'in the middle of the answer'): self.ask(m, how)
        (self.dir / engine.PROGRAM).unlink()
        with self.assertRaisesRegex(engine.EngineError, 'has no model engine'), self.model(): pass
        for said, code, text in (('ggml: failed to allocate buffer', 1, 'not enough free memory'), ("unknown model architecture: 'x'", 1, 'does not support'), ('', 0xC0000135, 'Install or unpack DENBOX AI again'), ('', 7, 'code 7')):
            self.assertIn(text, engine.why([said], code))


if __name__ == '__main__': unittest.main()
