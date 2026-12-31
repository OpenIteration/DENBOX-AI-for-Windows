"""tools/builtin.py: the files of the built-in engine on their way from the manifest into an app. The models are made up and nothing goes online."""
import contextlib, hashlib, io, json, os, pathlib, runpy, shutil, tempfile, unittest, unittest.mock, zlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
B = runpy.run_path(str(ROOT / 'tools/builtin.py')); E = B['E']; INSIDE = E['inside']


class Files(unittest.TestCase):
    def setUp(self):
        self.root = pathlib.Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.root); (self.root / 'engine').mkdir(); shutil.copy(ROOT / 'engine/LICENSE', self.root / 'engine'); (self.root / 'engine/instructions.txt').write_text('be quiet'); (self.root / 'engine/abilities.json').write_text('{}')
        self.m = json.loads((ROOT / 'engine/manifest.json').read_text('utf-8')); self.data = {}; self.cache, self.app = self.root / 'cache', self.root / 'app/builtin'
        for x in self.m['models']:
            B['made_up'](self.root / x['level'], len(self.data)); raw = next((self.root / x['level']).glob('*.gguf')).read_bytes(); f = dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest()); x.update(f, get=[f'https://example.org/{x["file"]}'], source=x['source'] | f); self.data[x['get'][0]] = raw
            x.update(E['inside'](next((self.root / x['level']).glob('*.gguf'))) | dict(context=9, quantization='Q4_K_M'))
            x['tokenizer'] = dict(kind='gpt2', pre='qwen2', tokens=9, sha256='5' * 64)
        self.write(); said = lambda path: {k: self.m['models'][0][k] for k in ('architecture', 'quantization', 'context', 'template', 'tokenizer')}
        p = unittest.mock.patch.dict(E, inside=said); p.start(); self.addCleanup(p.stop); self.asked = []

    def write(self): (self.root / 'engine/manifest.json').write_text(json.dumps(self.m), 'utf-8')
    def fetch(self, url, to, size): self.asked.append(url); to.write_bytes(self.data[url])
    def get(self, edition, **how): B['get'](edition, self.cache, self.root, how.pop('fetch', self.fetch), 3)
    def put(self, edition): shutil.rmtree(self.app, True); return B['put'](edition, self.cache, self.app, self.root)

    def test_the_real_manifest(self):
        """It is a true one, both editions come from it alone, and the texts beside it are the ones it names."""
        for edition, levels in (('standard', ['4b']), ('extended', ['4b', '8b'])): self.assertEqual([x['level'] for x in B['models'](B['manifest'](edition))], levels)
        for x in self.m['models']: self.assertEqual(E['digest'](ROOT / 'engine' / x['licence']['file']), x['licence']['sha256']); self.assertTrue(all(u.startswith('https://') for u in x['get']))
        with self.assertRaises(SystemExit): B['manifest']('huge')
        self.assertIn('\nengine/** -text\n', (ROOT / '.gitattributes').read_text('utf-8'))   # or git would change the line ends, and with them the hashes

    def test_both_editions(self):
        for edition, names in (('standard', 1), ('extended', 2)):
            self.get(edition); self.assertEqual(len(self.asked), names, 'what is there is not fetched again'); self.assertEqual(self.put(edition), [])
            at = E['check'](self.app); self.assertEqual((at['kind'], at['manifest']['edition'], len(at['models']), len(list(self.app.glob('*.gguf')))), ('ok', edition, names, names)); self.assertTrue(all(at['items'].values()))
            self.assertTrue(os.path.samefile(self.app / self.m['models'][0]['file'], self.cache / self.m['models'][0]['file']), 'no second copy on the disk')
            self.assertEqual(sum('Text: builtin/LICENSE' in r for r in B['notices'](self.app)), names)

    def test_what_is_not_the_file_of_the_manifest(self):
        url = self.m['models'][0]['get'][0]; good = self.data[url]; self.data[url] = good[:-1] + b'x'
        with self.assertRaisesRegex(SystemExit, 'not the file of the manifest'): self.get('standard')
        self.assertFalse((self.cache / self.m['models'][0]['file']).exists()); self.assertEqual(len(self.asked), 3)
        self.data[url] = good; self.get('standard'); file = self.cache / self.m['models'][0]['file']; file.write_bytes(good[:-1]); self.assertEqual(self.put('standard'), ['the built-in engine is not whole: size']); self.get('standard'); self.assertEqual(self.put('standard'), [], 'it was fetched again')
        file.unlink(); self.assertIn('is not there', self.put('standard')[0])
        self.get('standard'); self.m['models'][0]['quantization'] = 'Q8_0'; said = E['inside'](None)
        with unittest.mock.patch.dict(E, inside=lambda path: said | dict(quantization='Q4_K_M')): self.write(); self.assertIn('the file says Q4_K_M for quantization, the manifest Q8_0', self.put('standard')[0])
        self.m['least_engine'] = '99.0.0'; self.write(); self.assertIn('needs llama.cpp 99.0.0', self.put('standard')[0])

    def test_a_file_of_the_true_size_that_is_made_up(self):
        """As installer/trial.ps1 makes it, only smaller: it goes the whole way of a real one, says what the manifest says, and cannot be made smaller."""
        at = self.root / 'engine/manifest.json'; at.write_text((ROOT / 'engine/manifest.json').read_text('utf-8'), 'utf-8'); size = (5 << 20) + 7
        with unittest.mock.patch.dict(E, inside=INSIDE):
            B['stand_in'](self.cache, size, at); m = json.loads(at.read_text('utf-8')); x = m['models'][0]; file = self.cache / x['file']; raw = file.read_bytes()
            self.assertEqual((len(raw), x['bytes'], x['sha256'], x['quantization'], x['context']), (size, size, hashlib.sha256(raw).hexdigest(), 'Q4_K_M', 40960)); self.assertGreater(len(zlib.compress(raw, 9)), size)
            self.assertEqual(self.put('standard'), []); self.assertEqual(E['check'](self.app)['kind'], 'ok')
            with self.assertRaisesRegex(SystemExit, 'no room'): B['stand_in'](self.cache, 100, at)

    def test_no_room(self):
        with unittest.mock.patch.object(shutil, 'disk_usage', lambda p: unittest.mock.Mock(free=1 << 29)), self.assertRaisesRegex(SystemExit, 'in reserve'): self.get('standard')
        self.assertEqual(self.asked, [])

    def test_a_cut_connection_goes_on(self):
        """fetch() itself, with a made-up site: the second try asks for the rest, and nothing longer than the manifest says is written."""
        raw, asked = bytes(range(256)) * 40, []
        class Reply(io.BytesIO):
            status = 200
        def open_(request, timeout):
            start = dict(request.header_items()).get('Range'); asked.append(start); r = Reply(raw[int(start[6:-1]):] if start else raw[:5000]); r.status = 206 if start else 200; return r
        to = self.root / 'x.part'
        with unittest.mock.patch.object(B['urllib'].request, 'build_opener', lambda *_: unittest.mock.Mock(open=open_)):
            for _ in range(2): B['fetch']('https://example.org/x', to, len(raw))
            self.assertEqual((asked, to.read_bytes() == raw), ([None, 'bytes=5000-'], True))
            with self.assertRaisesRegex(OSError, 'larger'): to.write_bytes(raw[:100]); B['fetch']('https://example.org/x', to, 4000)
        with self.assertRaisesRegex(OSError, 'without https'): B['Secure']().redirect_request(None, None, 302, '', {}, 'http://example.org/x')


if __name__ == '__main__': unittest.main()
