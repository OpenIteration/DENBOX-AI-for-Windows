"""The script of card W16 (engines/), as far as it can be tried without the engines: a made-up server and made-up packages."""
import http.server, json, pathlib, re, runpy, tempfile, threading, unittest, zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
M = runpy.run_path(str(ROOT / 'engines/measure.py'))


class Server(http.server.BaseHTTPRequestHandler):
    """Speaks as llama-server does: a stream of `data:` lines, the counts in the last one."""
    protocol_version = 'HTTP/1.1'
    def log_message(self, *_): pass
    def do_GET(self): self.send_response(200); self.send_header('Content-Length', '0'); self.end_headers()
    def do_POST(self):
        asked = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.server.asked.append(asked)
        self.send_response(200); self.send_header('Transfer-Encoding', 'chunked'); self.end_headers()
        said = [dict(choices=[dict(delta=dict(role='assistant', content=None))])] + [dict(choices=[dict(delta=dict(content='ü '))])] * asked['max_tokens']
        for piece in (*said, dict(choices=[], usage=dict(prompt_tokens=7, completion_tokens=asked['max_tokens']))):
            data = f'data: {json.dumps(piece)}\n\n'.encode()
            self.wfile.write(b'%x\r\n%s\r\n' % (len(data), data))
        self.wfile.write(b'e\r\ndata: [DONE]\n\n\r\n0\r\n\r\n')


class Engines(unittest.TestCase):
    def test_an_answer(self):
        with http.server.ThreadingHTTPServer(('127.0.0.1', 0), Server) as s:
            s.asked = []
            threading.Thread(target=s.serve_forever, daemon=True).start()
            engine = object.__new__(M['Engine'])
            engine.port = s.server_port
            self.assertTrue(engine.ready())
            got = M['answer'](engine, 'Frage 🙂')
            s.shutdown()
        self.assertEqual((got['question_tokens'], got['answer_tokens'], got['pieces'], got['text'][:4]), (7, M['WORDS'], M['WORDS'], 'ü ü '))
        self.assertGreater(got['tokens_per_s'], 0)
        self.assertEqual((s.asked[0]['temperature'], s.asked[0]['cache_prompt'], s.asked[0]['stream']), (0, False, True))

    def test_the_list_of_files(self):
        with tempfile.TemporaryDirectory() as folder:
            f = pathlib.Path(folder)
            for d in ('llama', 'results'): (f / d).mkdir()
            (f / 'llama/llama-server.exe').write_bytes(b'..BoringSSL..License for cpp-httplib\n=====\n..')
            for name in ('ggml-cpu-x64.dll', 'libomp.dll', 'odd.dll'): (f / 'llama' / name).write_bytes(b'..')
            with open(f / 'llamafile.exe', 'wb') as out:
                out.write(b'MZ made up')
                with zipfile.ZipFile(out, 'a') as z: z.writestr('ggml-cuda.dll', 'x')
            (f / 'model.gguf').write_bytes(b'GGUF')
            M['files'](f)
            got = {r['file']: r for r in json.loads((f / 'results/files.json').read_text('utf-8'))}
            self.assertTrue(all((p / 'model.gguf').read_bytes() == b'GGUF' for p in M['places'](f)))
        self.assertEqual((got['llama-server.exe']['inside'], got['llama-server.exe']['licence_titles']), (['BoringSSL', 'cpp-httplib'], ['cpp-httplib']))
        self.assertIn('LLVM', got['libomp.dll']['what'])
        self.assertEqual([n for n, r in got.items() if r['licence'] == 'UNKNOWN'], ['odd.dll', 'inside/ggml-cuda.dll'])

    def test_it_can_only_start_by_the_label_and_keeps_no_model(self):
        flow = (ROOT / '.github/workflows/engines.yml').read_text('utf-8')
        self.assertIn("if: github.event.label.name == 'engines'", flow)
        self.assertEqual(re.findall(r'^  (\w+):$', flow.split('\npermissions:')[0].split('\non:\n')[1], re.M), ['pull_request'])
        self.assertIn('types: [labeled]', flow)
        self.assertNotRegex(flow, r'secrets|actions/cache|: write')
        self.assertEqual([u for u in re.findall(r'uses: (\S+)', flow) if not re.fullmatch(r'[\w/-]+@[0-9a-f]{40}', u)], [])
        self.assertEqual(re.findall(r'^ +(out/\S+)$', flow, re.M), ['out/engines/results/*.json', 'out/engines/results/*.txt'])
        plan = json.loads((ROOT / 'engines/engines.json').read_text('utf-8')); self.assertLessEqual(len(plan['candidates']), 2)
        for d in plan['downloads'] + plan['candidates']: self.assertRegex(d['url'] + ' ' + d['sha256'], r'^https://(github\.com|huggingface\.co)/\S+ [0-9a-f]{64}$')


if __name__ == '__main__': unittest.main()
