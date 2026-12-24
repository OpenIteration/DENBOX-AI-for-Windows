"""service/backends.py: a record that names no engine of Windows runs nothing, and a folder in another format says what to do. All models here are made up."""
import hashlib, json, os, pathlib, struct, subprocess, sys, tempfile, unittest, unittest.mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'service'))
import nokeys
import backends, contract, places

GGUF = b'GGUF' + struct.pack('<IQQ', 3, 1, 1)


def tensors(**about):
    table = json.dumps({'__metadata__': about, 'w': dict(dtype='F16', shape=[1], data_offsets=[0, 2])}).encode()
    return struct.pack('<Q', len(table)) + table + b'\0\0'


class Backends(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix='denbox tést '); self.addCleanup(t.cleanup)
        self.home = pathlib.Path(t.name).resolve()
        self.addCleanup(os.chdir, os.getcwd()); os.chdir(self.home)
        (self.home / 'app/engine').mkdir(parents=True); (self.home / 'app/engine/llama-server.exe').write_bytes(b'')
        self.patch(backends, APP=self.home / 'app')
        self.patch(backends, MODELS=[backends.MODELS[0] | dict(name='made up', size=len(GGUF), sha256=hashlib.sha256(GGUF).hexdigest())])
        if sys.platform != 'win32': self.like_windows()

    def like_windows(self):
        """The real places.py, also with the long form of a checked path. In this folder \\\\?\\ is a link to /, so a path in that form opens here, too, and
        written() refuses it as on Windows. Made up are: a path here gets a drive for the check, the place of an open file comes from its name, and a file held open can be changed."""
        os.symlink('/', '\\\\?\\')
        written = places.written
        def with_drive(path): written(path if path.startswith('\\') else 'C:' + path); return path
        self.patch(places, written=with_drive, place=lambda file: os.path.realpath(file.name), still=places.read)

    def patch(self, module, **new):
        p = unittest.mock.patch.multiple(module, **new); p.start(); self.addCleanup(p.stop)

    def folder(self, name, **files):
        d = self.home / name; d.mkdir()
        for n, data in files.items(): (d / n.replace('__', '.')).write_bytes(data)
        return d

    def refused(self, call, *a, kind=backends.EngineError):
        with self.assertRaises(kind) as e: call(*a)
        self.assertNotIn(str(self.home), str(e.exception))
        return str(e.exception)

    def record(self, v): (self.home / backends.ACTIVE).write_bytes(v if isinstance(v, bytes) else json.dumps(v).encode())

    def test_an_unknown_engine_runs_nothing(self):
        good = str(self.folder('good', m__gguf=GGUF) / 'm.gguf')
        for v, word in ((dict(runtime='llama-npu', path=good), 'does not have (“llama-npu”)'), (dict(runtime='LLAMA-CPU', path=good), 'does not have'), (dict(runtime='x\n\u202e' + 'y' * 99, path=good), '(“xyyy'),
                        (dict(path=good), 'does not say which engine'), (dict(runtime=['llama-cpu'], path=good), 'does not say which engine'), (dict(runtime='', path=good), 'does not say which engine'),
                        (dict(runtime='bundled', path=good), 'only Macs with an Apple chip'), (dict(runtime='omlx'), 'only Macs'), (dict(runtime='llama', path='/Users/x', file='m.gguf'), 'chosen in the Mac app'),
                        ([], 'damaged'), (b'{', 'damaged'), (b'\xff', 'damaged'), (b'[' * 100000, 'damaged'), (dict(runtime='llama-cpu'), 'damaged'), (dict(runtime='llama-cpu', path=7), 'damaged'),
                        (dict(runtime='llama-cpu', path=good, command='other.exe'), 'damaged'), (dict(runtime='llama-cpu', path=good + '.exe'), 'damaged')):
            with self.subTest(str(v)[:60]):
                self.record(v)
                said = self.refused(backends.chosen)
                self.assertIn(word, said); self.assertIn('nothing was loaded', said); self.assertNotIn('\n', said); self.assertLess(len(said), 200)
        for none in ('llama-npu', None, ['llama-cpu'], 'bundled'): self.assertFalse(backends.able(none)); self.assertFalse(backends.able(none, 'text'))

    def test_what_an_engine_can_do(self):
        for id, e in backends.ENGINES.items(): self.assertEqual(set(e), {'name', 'program', 'format', 'can'}); self.assertNotIn(id, backends.ON_MAC); self.assertTrue(backends.able(id, 'text'))
        backends.choose(str(self.folder('m', a__gguf=GGUF)))
        self.assertTrue(backends.chosen('text', 'stop')['path'].endswith('a.gguf'))
        self.assertIn('cannot do that', self.refused(backends.chosen, 'pictures'))

    def test_choosing(self):
        self.refused(backends.chosen, kind=backends.NoEngine)
        d = self.folder('Models 模型', a__gguf=GGUF)
        (d / 'mmproj-a.gguf').write_bytes(GGUF); (d / '.b.gguf').write_bytes(GGUF)
        self.assertEqual(backends.choose(str(d)), dict(runtime='llama-cpu', path=str(d / 'a.gguf')))
        self.assertEqual(sorted(p.name for p in self.home.iterdir() if p.name[0] != '\\'), ['Models 模型', backends.ACTIVE, 'app'])   # nothing half written is left
        before = (self.home / backends.ACTIVE).read_bytes()
        (d / 'c.gguf').write_bytes(b'not a model')
        self.assertIn('There are 2 models', self.refused(backends.choose, str(d)))
        self.assertIn('is not a GGUF model', self.refused(backends.choose, str(d / 'c.gguf')))
        self.assertIn('is not where it was', self.refused(backends.choose, str(d / 'gone.gguf')))
        self.assertIn('is not there', self.refused(backends.choose, str(d / 'gone' / 'a.gguf'), kind=places.Refused))
        self.assertEqual((self.home / backends.ACTIVE).read_bytes(), before)   # the old choice stays
        (d / 'a.gguf').unlink()
        self.assertIn('is not where it was. Choose a model again.', self.refused(backends.chosen))
        self.record(dict(runtime='none')); self.refused(backends.chosen, kind=backends.NoEngine)
        (d / 'a.gguf').write_bytes(GGUF); backends.choose(str(d / 'a.gguf')); (self.home / 'app/engine/llama-server.exe').unlink()
        self.refused(backends.chosen, kind=backends.NoEngine)

    def test_a_checked_path_is_opened_as_it_is(self):
        d = self.folder('long', m__gguf=GGUF)
        there = places.allowed(str(d / 'm.gguf'))
        self.assertTrue(there.startswith('\\\\?\\'))
        with self.assertRaises(places.Refused): places.read(there)   # nobody may write this form
        with places.opened(there) as f: self.assertEqual(f.read(), GGUF)
        self.assertEqual(backends.model(str(d)), there)

    def test_a_file_that_cannot_be_opened_is_no_other_format(self):
        d = self.folder('mlx', model__safetensors=tensors(format='mlx'))
        for e, word in ((PermissionError(13, 'x'), 'did not allow reading'), (places.Refused('That folder was changed in the meantime. Try again.'), 'changed in the meantime')):
            with self.subTest(word), unittest.mock.patch.object(places, 'opened', side_effect=e): self.assertIn(word, self.refused(backends.choose, str(d), kind=ValueError))
        try: os.symlink(d / 'model.safetensors', self.folder('linked') / 'model.safetensors')
        except OSError: self.skipTest('this user may not make links')
        self.assertIn('only a link', self.refused(backends.choose, str(self.home / 'linked')))

    def test_only_the_one_checked_model(self):
        d = self.folder('two', good__gguf=GGUF, changed__gguf=GGUF[:-1] + b'x', longer__gguf=GGUF + b'x')
        backends.choose(str(d / 'good.gguf'))
        for name in ('changed.gguf', 'longer.gguf'): self.assertEqual(self.refused(backends.choose, str(d / name)), backends.only())
        v = backends.listing(17 << 30)
        self.assertEqual((v['trouble'], v['memory'], v['installed'], v['active']['model'], v['active']['size']), ('', 17, [v['active']], backends.MODELS[0]['name'], len(GGUF)))
        self.assertNotIn(str(self.home), json.dumps(v, ensure_ascii=False))
        backends.forget(); v = backends.listing()
        self.assertEqual((v['trouble'], v['installed'], v['active']), ('', [], None))
        self.assertTrue((d / 'good.gguf').exists())   # the file belongs to the person

    def test_a_model_in_parts(self):
        d = self.folder('parts')
        for n in (1, 3): (d / f'big-0000{n}-of-00003.gguf').write_bytes(GGUF)
        self.assertIn('has 3 parts, and 1 of them', self.refused(backends.model, str(d)))
        (d / 'big-00002-of-00003.gguf').write_bytes(GGUF)
        for pick in (d, d / 'big-00003-of-00003.gguf'): self.assertEqual(pathlib.Path(places.usual(backends.model(str(pick)))), d / 'big-00001-of-00003.gguf')

    def test_other_formats_say_what_to_do(self):
        packed = json.dumps(dict(quantization=dict(group_size=64, bits=4))).encode()
        mlx = self.folder('Qwen3-0.6B-MLX-4bit', model__safetensors=tensors(format='mlx'), config__json=b'{}')
        for d in (mlx, self.folder('Qwen3-0.6B-4bit', model__safetensors=tensors(), config__json=packed)):
            for pick in (d, d / 'model.safetensors'):
                said = self.refused(backends.choose, str(pick))
                self.assertIn('MLX format, which only Macs with an Apple chip can run', said); self.assertIn('Search Hugging Face for “Qwen3-0.6B GGUF”, and download one file that ends in .gguf.', said)
        self.assertFalse((self.home / backends.ACTIVE).exists())
        self.assertIn('“GGUF” and the name of this model', self.refused(backends.choose, str(self.folder('0123456789' * 4, model__safetensors=tensors(format='mlx')))))
        for files, word in ((dict(model__safetensors=tensors(format='pt'), config__json=b'{'), 'safetensors format'), (dict(model__safetensors=b'\xff' * 9), 'safetensors format'), (dict(model__safetensors=b''), 'safetensors format'),
                            (dict(pytorch_model__bin=b'x'), 'can hold programs'), (dict(model__onnx=b'x'), 'ONNX format'), (dict(notes__txt=b'x'), 'no model here'), ({}, 'no model here')):
            with self.subTest(str(files)[:50]): self.assertIn(word, self.refused(backends.choose, str(self.folder(f'other{len(os.listdir())}', **files))))
        both = self.folder('both', model__safetensors=tensors(format='mlx'), m__gguf=GGUF)
        self.assertEqual(pathlib.Path(backends.choose(str(both))['path']).name, 'm.gguf')

    def test_the_service_explains_it_and_keeps_the_question(self):
        """The real service. Its app folder has no engine."""
        def asked():
            lines = [contract.line(type='request', id=1, body=dict(action='ask', q='My question', room=1, files=[])), contract.line(type='request', id=2, body=dict(action='models', op='list', id=5)), contract.line(type='request', id=3, body=dict(action='unwait', room=1))]
            p = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(ROOT / 'service/denbox_service.py'), str(ROOT / 'upstream/store.py')], cwd=self.home, env={k: v for k, v in os.environ.items() if k != 'DENBOX_NO_NET'}, input=b'\n'.join(lines) + b'\n', capture_output=True, timeout=60)
            answers = [contract.answer(l) for l in p.stdout.splitlines()]
            self.assertEqual((p.returncode, [a['type'] for a in answers]), (0, ['ready', 'reply', 'reply', 'reply']), p.stderr.decode())
            self.assertEqual(answers[1]['pages'][0]['waits']['q'], 'My question')   # it waits in its chat
            v = answers[2]['pages'][-1]['dev']['ok']; asked.auto = v['auto']; return v['trouble']
        self.assertEqual(asked(), ''); self.assertEqual((asked.auto['why'], asked.auto['error']), ('error', 'This copy of DENBOX AI has no model engine, so a model would be of no use.'))
        self.record(dict(runtime='llama-npu', path='C:\\m.gguf')); self.assertIn('(“llama-npu”), so nothing was loaded. Choose a model again.', asked()); self.assertEqual(asked.auto['why'], 'away')
        self.record(dict(runtime='bundled', path='/Users/somebody/m')); self.assertIn('Windows needs a GGUF version of it.', asked())
        self.record(dict(runtime='llama-cpu', path='C:\\models\\m.gguf')); self.assertEqual(asked(), 'This copy of DENBOX AI has no model engine.')


if __name__ == '__main__': unittest.main()
