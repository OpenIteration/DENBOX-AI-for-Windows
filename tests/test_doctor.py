"""service/doctor.py on made-up GGUF files: what is wrong with a file or a set of parts, and that each kind of problem gets its own advice."""
import contextlib, json, os, pathlib, struct, sys, time, unittest, unittest.mock

import test_backends
import backends, denbox_service, doctor, places

WINDOWS = sys.platform == 'win32'
text = lambda x: struct.pack('<Q', len(x.encode())) + x.encode()


def value(v):
    if isinstance(v, str): return struct.pack('<I', 8) + text(v)
    if isinstance(v, list): return struct.pack('<IIQ', 9, 8, len(v)) + b''.join(map(text, v))
    return struct.pack('<II', 4, v)


def gguf(names=('a', 'b'), kind=0, version=3, tensors=None, drop=(), **more):
    """A small whole model file. Every tensor holds four numbers, in 32 bytes. A name in `more` has __ for a dot."""
    meta = {'general.architecture': 'llama', 'general.license': 'mit', 'tokenizer.ggml.model': 'gpt2', 'tokenizer.ggml.tokens': ['a', 'b'], 'tokenizer.chat_template': '{{ x }}'} | {k.replace('__', '.'): v for k, v in more.items()}
    meta = {k: v for k, v in meta.items() if k not in drop}
    head = b'GGUF' + struct.pack('<IQQ', version, len(names) if tensors is None else tensors, len(meta)) + b''.join(text(k) + value(v) for k, v in meta.items())
    for i, n in enumerate(names): head += text(n) + struct.pack('<IQIQ', 1, 4, kind, 32 * i)
    return head + b'\0' * (-len(head) % 32) + b'\0' * (32 * len(names))


def parts(count=3, all_=None, stem='m', **more):
    """The files of a model in parts, two tensors in each."""
    return {f'{stem}-{i + 1:05}-of-{count:05}.gguf': gguf((f't{2 * i}', f't{2 * i + 1}'), split__no=i, split__count=count, split__tensors__count=all_ or 2 * count, **more) for i in range(count)}


class Doctor(test_backends.Backends):
    def put(self, name, files):
        d = self.home / name
        d.mkdir()
        for n, data in files.items(): (d / n).write_bytes(data)
        return d

    def look(self, path, **pc):
        """The report, after checking that it changed nothing, names no place, and speaks of Windows."""
        def raw(p):
            try: return p.read_bytes()
            except PermissionError: return None   # another program has it open
        def state(): return {str(p): (p.stat().st_mtime_ns, raw(p)) for p in self.home.rglob('*') if p.is_file()}
        before = state()
        r = doctor.inspect(str(path), **pc)
        self.assertEqual(state(), before)
        said = json.dumps(r, ensure_ascii=False)
        self.assertNotIn(str(self.home).replace('\\', '\\\\'), said)
        if r['facts']: self.assertNotRegex(said, r'\bMac\b|Finder|\bMLX\b|Trash')
        self.assertEqual(r['verdict'] == 'blocked', any(f['level'] == 'blocker' for f in r['findings']))
        self.assertTrue(all(f['text'] and f['action'] for f in r['findings']), r['findings'])
        return r

    def bad(self, path, code, words, **pc):
        """This is the one problem. Returns the advice."""
        r = self.look(path, **pc)
        found = [f for f in r['findings'] if f['level'] == 'blocker']
        self.assertEqual([f['code'] for f in found], [code], found)
        self.assertIn(words, found[0]['text'])
        self.assertEqual(r['capabilities']['text']['status'], 'unsupported')
        return found[0]['action']

    def test_good(self):
        """One file and a set of parts pass, whichever part is chosen. The report does not promise that the model can be used."""
        one, many = self.put('one 茶', {'m.gguf': gguf()}), self.put('many', parts())
        for path, count in ((one, 1), (one / 'm.gguf', 1), (many, 3), *((many / n, 3) for n in parts())):
            with self.subTest(path.name):
                r = self.look(path, total=8 << 30, now=8 << 30, free=1 << 40)
                self.assertEqual((r['verdict'], r['findings'], r['facts']['format'], r['facts']['architecture'], r['facts']['gguf']['parts'], r['facts']['gguf']['tensors']), ('passed', [], 'GGUF', 'llama', count, 2 * count))
                self.assertEqual(r['facts']['weights_bytes'], sum(p.stat().st_size for p in path.iterdir()) if path.is_dir() else sum(p.stat().st_size for p in path.parent.iterdir()))
                self.assertIn('is checked when you choose it', r['capabilities']['text']['why'])
                self.assertEqual(doctor.blocker(str(path)), '')

    def test_parts_and_their_own_advice(self):
        """Cut off, missing, from another model, in use: four problems, four different things to do."""
        cut, gone, mixed = parts(), parts(), parts()
        name = 'm-00002-of-00003.gguf'
        cut[name] = cut[name][:-33]
        del gone[name]
        mixed[name] = parts(all_=9)[name]
        advice = [self.bad(self.put('cut', cut), 'INTEGRITY_FAILED', name), self.bad(self.put('gone', gone), 'COMPANION_MISSING', f'1 of 3 parts missing: {name}'), self.bad(self.put('mixed', mixed), 'PARTS_MIXED', 'do not belong together')]
        whole = self.put('whole', parts())
        with self.busy(whole / name): advice.append(self.bad(whole, 'FILE_BUSY', f'{name} cannot be read'))
        self.assertEqual(len(set(advice)), 4, advice)
        for a, word in zip(advice, ('Download this file again', 'Download the missing parts', 'different models', 'Another program')): self.assertIn(word, a)
        self.assertIn(name, doctor.blocker(str(self.home / 'cut')))
        self.assertIn('Download this file again', doctor.blocker(str(self.home / 'cut')))

    @contextlib.contextmanager
    def busy(self, path):
        """Another program has this file open and shares it with nobody."""
        if WINDOWS:
            handle = places.kernel.CreateFileW(str(path), 0x80000000, 0, None, 3, 0, None)
            self.assertNotEqual(handle, places.wintypes.HANDLE(-1).value)
            try: yield
            finally: places.kernel.CloseHandle(handle)
        else:
            real = open
            def refuse(p, *a, **more):
                if os.path.basename(str(p)) == path.name: raise PermissionError(13, 'in use')
                return real(p, *a, **more)
            with unittest.mock.patch.dict(doctor.shared()['gguf_header'].__globals__, open=refuse): yield

    def test_other_ways_to_mix_parts(self):
        renamed, twice, two, few = parts(), parts(), parts(), parts()
        renamed['m-00002-of-00003.gguf'] = renamed['m-00003-of-00003.gguf']
        twice['m-00002-of-00003.gguf'] = gguf(('t0', 't3'), split__no=1, split__count=3, split__tensors__count=6)
        two['m-00002-of-00003.gguf'] = parts(2)['m-00002-of-00002.gguf']
        few['m-00002-of-00003.gguf'] = gguf()
        for n, (files, words) in enumerate(((renamed, 'says inside that it is part 3 of 3'), (two, 'says inside that it is part 2 of 2'), (few, 'not part of a split model'))):
            with self.subTest(words): self.assertIn('different models', self.bad(self.put(f'x{n}', files), 'PARTS_MIXED', words))
        r = self.look(self.put('twice', twice))
        self.assertEqual({f['code'] for f in r['findings']}, {'PARTS_MIXED'})
        self.assertIn('repeats tensor t0', str(r['findings']))
        self.assertIn('part 1 of 3', self.look(self.put('alone', {'renamed.gguf': parts()['m-00001-of-00003.gguf']}) / 'renamed.gguf')['findings'][0]['text'])
        self.bad(self.put('two models', parts() | parts(2, stem='other')), 'SEVERAL_MODELS', 'There are 2 GGUF models')

    def test_one_file_that_does_not_fit(self):
        good = gguf()
        for n, (data, code, words, does) in enumerate((
                (good[:-33], 'INTEGRITY_FAILED', 'cut off', 'again'), (good[:60], 'INTEGRITY_FAILED', 'more than a 60-byte file can hold', 'again'), (good[:200], 'INTEGRITY_FAILED', 'm.gguf', 'again'), (b'', 'INTEGRITY_FAILED', 'm.gguf', 'again'), (b'GGML' + good[4:], 'INTEGRITY_FAILED', 'signature', 'again'),
                (gguf(tensors=2 ** 40), 'INTEGRITY_FAILED', 'claims', 'again'), (b'version https://git-lfs.github.com/spec/v1\noid sha256:' + b'0' * 64 + b'\nsize 5\n', 'INTEGRITY_FAILED', 'm.gguf', 'again'),
                (gguf(kind=77), 'NUMBERS_UNREAD', 'number type 77', 'Q4_K_M'), (gguf(version=9), 'NUMBERS_UNREAD', 'version 9', 'Q4_K_M'),
                (gguf(general__architecture='zeta'), 'ARCH_UNRECOGNIZED', '"zeta" is not supported by the built-in llama.cpp engine', 'another|supported family'), (gguf(general__architecture='bert'), 'NOT_A_MODEL', 'does not answer', 'chat model'),
                (gguf(general__type='mmproj', general__architecture='clip'), 'NOT_A_MODEL', 'addition to a model', 'chat model'), (gguf(drop=['tokenizer.ggml.model']), 'INTEGRITY_FAILED', 'no tokenizer', 'again'))):
            with self.subTest(words):
                start = time.monotonic()
                self.assertRegex(self.bad(self.put(str(n), {'m.gguf': data}) / 'm.gguf', code, words), does)
                self.assertLess(time.monotonic() - start, 5)

    def test_this_pc(self):
        one = self.put('one', {'m.gguf': gguf()})
        self.assertIn('smaller', self.bad(one, 'MEMORY_ADMISSION_DENIED', 'this PC has', total=1 << 28))
        self.assertEqual(self.look(one, total=8 << 30, now=8 << 30)['facts']['memory_estimate_gb'], 0.3)   # memory.py: next to no weights, and the reserve
        r = self.look(one, total=8 << 30, now=1 << 20)   # short only now: said, and no reason against the model
        self.assertEqual((r['verdict'], [f['code'] for f in r['findings']]), ('passed', ['MEMORY_SHORT_NOW'])); self.assertIn('0.0 GB is free now', r['findings'][0]['text'])
        self.assertIn('Recycle Bin', self.bad(one, 'NO_SPACE', 'This PC has only 1 MB', free=1_000_000))
        r = self.look(self.put('no template', {'m.gguf': gguf(drop=['tokenizer.chat_template'])}))
        self.assertEqual((r['verdict'], [f['code'] for f in r['findings']]), ('attention', ['TEMPLATE_MISSING']))

    def test_other_formats(self):
        """They are not opened as models, and the advice is that of backends.py."""
        mlx = self.put('Qwen-4bit', {'model.safetensors': test_backends.tensors(format='mlx'), 'config.json': b'{}'})
        self.assertIn('only Macs', self.bad(mlx, 'FORMAT_UNKNOWN', 'no GGUF model'))
        self.assertIn('safetensors format', self.bad(self.put('st', {'model.safetensors': test_backends.tensors()}) / 'model.safetensors', 'FORMAT_UNKNOWN', 'no GGUF'))
        self.assertIn('can hold programs', self.bad(self.put('pk', {'model.bin': b'x'}), 'FORMAT_UNKNOWN', 'no GGUF'))
        self.assertIn('ends in .gguf', self.bad(self.put('empty', {}), 'FORMAT_UNKNOWN', 'no GGUF'))
        both = self.put('both', {'m.gguf': gguf(), 'model.safetensors': test_backends.tensors()})
        self.assertEqual([self.look(p)['verdict'] for p in (both, both / 'm.gguf')], ['passed'] * 2)   # as in backends.model()
        self.assertIn('is not there', self.refused(doctor.inspect, str(self.home / 'nothing.gguf')))
        self.assertIn('full path', self.refused(doctor.inspect, 'model.gguf'))

    def test_the_same_files_as_the_choice(self):
        """What the doctor lets pass is what backends.model() takes, and the other way round. Subfolders do not count."""
        deep = self.put('deep', {}); (deep / 'inside').mkdir(); (deep / 'inside/m.gguf').write_bytes(gguf())
        self.bad(deep, 'FORMAT_UNKNOWN', 'no GGUF')
        for path in (deep, deep / 'inside', self.put('set', parts()), self.put('two', {'a.gguf': gguf(), 'b.gguf': gguf()}), self.put('hidden', {'.m.gguf': gguf()}), self.put('upper', {'M.GGUF': gguf()})):
            try: takes = bool(backends.model(str(path)))
            except backends.EngineError: takes = False
            with self.subTest(path.name): self.assertEqual(doctor.blocker(str(path)) == '', takes)
        r = self.look(self.put('half', {'m.gguf': gguf(), 'n.gguf.part': b'x'}))
        self.assertEqual((r['verdict'], [f['code'] for f in r['findings']]), ('passed', ['DOWNLOAD_UNFINISHED']))

    def test_no_link_is_followed(self):
        """Neither to a model nor to its picture part. Following one to another computer would sign in there."""
        away = self.put('away', {'m.gguf': gguf()})
        for n, name in enumerate(('m.gguf', 'mmproj.gguf')):
            d = self.put(f'l{n}', {} if name == 'm.gguf' else {'m.gguf': gguf()})
            try: (d / name).symlink_to(away / 'm.gguf')
            except OSError: self.skipTest('links need a right that this account does not have')
            seen, real = [], os.stat
            def stat(p, *a, **more):
                if os.path.basename(str(p)) == name and more.get('follow_symlinks', True): seen.append(p)
                return real(p, *a, **more)
            with unittest.mock.patch.object(os, 'stat', stat): r = doctor.inspect(str(d))
            self.assertEqual(([f['code'] for f in r['findings']], seen), (['LINK_OUTSIDE'], []))
            self.assertIn('Copy the files', r['findings'][0]['action'])

    def test_pictures(self):
        """A model that could see pictures is not said to do so here."""
        eye = gguf(general__type='mmproj', general__architecture='clip', drop=['tokenizer.ggml.model', 'tokenizer.chat_template'])
        r = self.look(self.put('see', {'m.gguf': gguf(general__architecture='qwen3vl'), 'mmproj.gguf': eye}))
        self.assertEqual((r['facts']['file'], r['capabilities']['pictures']), ('m.gguf', dict(status='unsupported', why='DENBOX AI for Windows cannot look at pictures yet.')))

    def test_the_report_as_a_file(self):
        """It says the same as the page, and neither where the model is nor who the person is."""
        self.patch(denbox_service.guard, take_back=lambda: None)
        if not WINDOWS: self.patch(places, held=lambda folder: contextlib.nullcontext(places.usual(folder)))
        s, out = denbox_service.Service(test_backends.ROOT / 'upstream/store.py'), self.home / 'report 茶.txt'
        self.addCleanup(s.close)
        def ask(action, path): return s.act(dict(action=action, id=5, path=str(path)))[0]['dev']
        self.assertIn('first', ask('modelReport', out)['error'])
        name = 'Zimtstern-tune-Zimtsterne.gguf'
        d = self.put('of Zimtstern', {name: gguf(kind=77, general__license='mit ![x](http://a.example/zimtstern)')})
        with unittest.mock.patch.dict(os.environ, USERPROFILE='C:\\Users\\Zimtstern\\'if WINDOWS else '/Users/Zimtstern/'):
            shown = ask('modelCheck', d / name)['ok']['doctor']
            self.assertIn('Saved the report', ask('modelReport', out)['ok']['notice'])
            said = out.read_bytes().decode('utf-8')
            for problem in shown['findings']: self.assertIn(problem['action'], said)
            self.assertIn('Model: (name)-tune-Zimtsterne.gguf\r\nResult: Cannot be used yet\r\n', said)
            self.assertIn('[Problem] ', said); self.assertIn('(NUMBERS_UNREAD)', said)
            self.assertNotRegex(said, r'(?i)zimtstern\b|\bMac\b|Finder|of \(name\)'); self.assertNotIn(str(self.home), said)
            (d / name).write_bytes(gguf())
            ask('modelCheck', d / name); ask('modelReport', out)
        said = out.read_text('utf-8')
        self.assertIn('Result: Passed the file checks\n', said); self.assertIn('No problems found.', said); self.assertIn('License: mit\n', said)
        with unittest.mock.patch('os.replace', side_effect=PermissionError): self.assertIn('could not be saved', ask('modelReport', out)['error'])
        self.assertEqual(sorted(p.name for p in self.home.iterdir() if p.name.startswith('.denbox') or p.suffix == '.txt'), [out.name])

    def test_from_the_page(self):
        """The service answers the picked file with a report, checks the same one again, and lets no broken one be chosen. A path that the page puts in is not looked at."""
        cut = self.put('cut', {'m.gguf': gguf()[:-33]}) / 'm.gguf'
        self.patch(denbox_service.guard, take_back=lambda: None)
        s = denbox_service.Service(test_backends.ROOT / 'upstream/store.py'); self.addCleanup(s.close)
        def ask(**x): return s.act(dict(id=5, **x))[0]['dev']
        self.assertIn('once more', ask(action='models', op='doctor', again=1, path=str(cut))['error'])
        self.assertEqual(ask(action='modelCheck', path=str(cut))['ok']['doctor']['verdict'], 'blocked')
        self.assertIn('Download this file again', ask(action='modelPick', path=str(cut))['error'])
        self.assertIn('Download this file again', ask(action='models', op='import', again=1)['error'])
        cut.write_bytes(gguf())
        self.assertEqual(ask(action='models', op='doctor', again=1, path='x')['ok']['doctor']['verdict'], 'passed')
        self.assertIn('none of the AI models that this version', ask(action='models', op='import', again=1)['error'])
        self.assertFalse(os.path.exists(backends.ACTIVE))
        with unittest.mock.patch.object(backends, 'known', lambda file, stopped=None: True): v = ask(action='models', op='import', again=1)['ok']
        self.assertEqual((v['active']['model'], v['doctor']), ('m', None))
        try: raise RuntimeError
        except RuntimeError as e: self.assertIn('error', s.failed(dict(action='models', id=5), e)[0]['dev'])   # the page waits for this

    def test_our_engine_is_the_one_of_the_lists(self):
        """The shared lists are from llama.cpp 1.2.0. A newer engine reads more, so they have to be compared then."""
        self.assertEqual(json.loads((test_backends.ROOT / 'engines/built.json').read_text('utf-8'))['version'], '1.2.0')
        self.assertRegex((test_backends.ROOT / 'upstream/doctor.py').read_text('utf-8'), r'from its source at v1\.2\.0\.')


for name in [n for n in vars(test_backends.Backends) if n.startswith('test_')]: setattr(Doctor, name, None)   # only its made-up Windows is used here
if __name__ == '__main__': unittest.main()
