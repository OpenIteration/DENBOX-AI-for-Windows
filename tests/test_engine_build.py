"""The script of card W17 that builds the model engine (engines/build.*), as far as it can be tried without a compiler: with a made-up archive and made-up programs."""
import contextlib, io, json, pathlib, re, runpy, struct, subprocess, sys, tarfile, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
B = runpy.run_path(str(ROOT / 'engines/build.py'))
PLAN = B['PLAN']


def program(needs, later=(), extra=b''):
    """The smallest file that has the import tables of a Windows program: one section, at 4096 in memory and at 1024 in the file."""
    body = bytearray(8192)
    text = 4096
    def put(name):
        nonlocal text
        body[text:text + len(name) + 1] = name.encode() + b'\0'
        text += len(name) + 1
        return text - len(name) - 1 + 4096
    for n, name in enumerate(needs): struct.pack_into('<IIIII', body, 20 * n, 1, 0, 0, put(name), 1)
    for n, name in enumerate(later): struct.pack_into('<II', body, 2048 + 32 * n, 1, put(name))
    head = bytearray(1024)
    head[:2] = b'MZ'; struct.pack_into('<I', head, 60, 128); head[128:132] = b'PE\0\0'
    struct.pack_into('<HHIIIHH', head, 132, 0x8664, 1, 0, 0, 0, 240, 0)
    struct.pack_into('<H', head, 152, 0x20b)
    struct.pack_into('<I', head, 152 + 112 + 8, 4096)
    if later: struct.pack_into('<I', head, 152 + 112 + 8 * 13, 4096 + 2048)
    struct.pack_into('<8sIIII', head, 152 + 240, b'.rdata', 8192, 4096, 8192, 1024)
    return bytes(head) + bytes(body) + extra


class Build(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.dir = pathlib.Path(t.name)

    def said(self, what, *a):
        """What it prints, and whether it was content."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try: B[what](*a); ok = True
            except SystemExit as e: ok = False; print(e)
        return ok, out.getvalue()

    def test_the_tree_is_the_one_git_makes(self):
        # Known from git itself: git write-tree of these three files, `a.b` and `a/` in git's order, one file executable.
        archive = self.dir / 'a.tar.gz'
        with tarfile.open(archive, 'w:gz') as tar:
            for name, mode, text in (('x/a/run.sh', 0o755, b'#!/bin/sh\r\n'), ('x/a.b', 0o644, b'one\n'), ('x/z', 0o644, b'')):
                m = tarfile.TarInfo(name); m.mode, m.size = mode, len(text); tar.addfile(m, io.BytesIO(text))
        self.assertEqual(B['tree'](archive), '896e597daf833433230ebbc1bde1e98d881e7052')
        ok, said = self.said('source', self.dir) if archive.rename(self.dir / 'llama.cpp.tar.gz') else None
        self.assertFalse(ok); self.assertIn('not the expected one', said)
        self.assertFalse((self.dir / 'unpacked').exists())

    def test_what_a_program_needs(self):
        f = self.dir / 'a.dll'
        f.write_bytes(program(['KERNEL32.dll', 'MSVCP140.dll'], ['WS2_32.dll']))
        self.assertEqual(B['imports'](f), ['kernel32.dll', 'msvcp140.dll', 'ws2_32.dll'])
        f.write_bytes(b'MZ' + bytes(200))
        with self.assertRaises(ValueError): B['imports'](f)
        if sys.platform == 'win32': self.assertIn('kernel32.dll', B['imports'](pathlib.Path(sys.executable)))

    def made(self):
        folder = self.dir / 'made'; folder.mkdir()
        for name in PLAN['files']: (folder / name).write_bytes(program(['KERNEL32.dll', 'ggml-base.dll', 'api-ms-win-crt-heap-l1-1-0.dll']) if '.' in name else b'licence')
        return folder, self.dir / 'engine.json'

    def test_a_good_result_and_a_changed_one(self):
        folder, to = self.made()
        ok, said = self.said('check', folder, to)
        self.assertTrue(ok, said)
        self.assertEqual(len(json.loads(to.read_text('utf-8'))['files']), len(PLAN['files']))
        self.assertTrue(self.said('verify', folder, to)[0])
        (folder / 'llama.dll').write_bytes(program(['KERNEL32.dll'])); (folder / 'odd.dll').write_bytes(b'')
        ok, said = self.said('verify', folder, to)
        self.assertFalse(ok); self.assertIn('llama.dll, odd.dll', said)

    def test_what_must_not_be_there(self):
        folder, to = self.made()
        (folder / 'ggml-cpu-zen4.dll').unlink()
        (folder / 'llama.dll').write_bytes(program(['odd.dll']))
        (folder / 'mtmd.dll').write_bytes(program([], extra=b'..BoringSSL..'))
        (folder / 'ggml.dll').write_bytes(program(['VCRUNTIME140.dll'])); (folder / 'ggml-base.dll').write_bytes(program(['MSVCP140.dll']))
        ok, said = self.said('check', folder, to)
        self.assertFalse(ok); self.assertFalse(to.exists())
        for text in ("['ggml-cpu-zen4.dll']", 'llama.dll needs odd.dll', 'mtmd.dll contains BoringSSL', 'ggml.dll needs vcruntime140.dll from Microsoft', 'ggml-base.dll needs msvcp140.dll from Microsoft'): self.assertIn(text, said)

    def test_the_plan(self):
        options = [o for group in PLAN['options'].values() for o in group]
        self.assertEqual(len({o.split('=')[0] for o in options}), len(options))
        self.assertIn(f"LLAMA_BUILD_NUMBER={PLAN['build']}", options); self.assertIn(f"LLAMA_BUILD_COMMIT={PLAN['commit']}", options)
        for kind in ('EXE', 'SHARED', 'MODULE'): self.assertIn(f'CMAKE_{kind}_LINKER_FLAGS=-Wl,--no-insert-timestamp,-s', options)   # no time of day in the files
        # llvm-mingw's compiler and no other: nothing of Microsoft's compiler and its libraries goes into a file.
        for language, program in (('C', 'clang'), ('CXX', 'clang++'), ('RC', 'windres')): self.assertIn(f'CMAKE_{language}_COMPILER=x86_64-w64-mingw32-{program}', options)
        self.assertNotRegex(' '.join(options), r'(?i)msvc|toolchain|MultiThreaded|\.lib\b')
        script = (ROOT / 'engines/build.ps1').read_text('utf-8')
        self.assertNotRegex(script, r'(?i)vcvars|\.INCLUDE\b|\.LIB\b')
        self.assertIn('if ($theirs) { throw "Microsoft\'s compiler is in the way', script)
        self.assertIn("if target != 'x86_64-w64-windows-gnu':", (ROOT / 'engines/build.py').read_text('utf-8'))
        for name in PLAN['from llvm-mingw']: self.assertIn(name, PLAN['files'])
        self.assertEqual(sum(f.startswith('ggml-cpu-') for f in PLAN['files']), 14)
        for d in PLAN['downloads']: self.assertRegex(f"{d['url']} {d['sha256']} {d['size']}", r'^https://(codeload\.github\.com|github\.com|raw\.githubusercontent\.com)/\S+ [0-9a-f]{64} \d+$')

    def test_the_compiler_is_checked_before_it_is_unpacked(self):
        """llvm-mingw publishes no signed record of its build, so the pinned hash is the one check. The licence texts are of the same versions."""
        script = (ROOT / 'engines/build.ps1').read_text('utf-8')
        steps = [script.index(t) for t in ('  Get-Checked (', '& 7z.exe x "$work\\llvm-mingw.zip"', '  Block-Network ')]
        self.assertEqual(steps, sorted(steps))
        compiler = PLAN['downloads'][1]
        release = re.fullmatch(r'llvm-mingw (\d{8})', compiler['name'])[1]
        self.assertEqual(compiler['url'], f'https://github.com/mstorsjo/llvm-mingw/releases/download/{release}/llvm-mingw-{release}-ucrt-x86_64.zip')
        self.assertIn(f'"$work\\llvm-mingw-{release}-ucrt-x86_64"', script)
        self.assertEqual((compiler['size'], compiler['sha256']), (187504083, 'b9b68a4d276e16fa25802aaba458e4638f64b3884c290aaccdc2d87083b6ca35'))
        version = re.search(r'compiler identification is Clang ([\d.]+)', (ROOT / 'engines/build.py').read_text('utf-8'))[1]
        self.assertEqual(sum(f'/llvmorg-{version}/' in d['url'] for d in PLAN['downloads']), 5)
        self.assertEqual({d['file'] for d in PLAN['downloads'] if d['file'].startswith('LICENSE-')}, {n for n in PLAN['files'] if n.startswith('LICENSE-')})

    def test_it_starts_only_by_its_label_or_by_hand_and_keeps_only_our_own_files(self):
        kept = dict(build=['out/engine', 'out/engine.json', 'out/engine.json', 'out/engine-log.txt'], answer=['out/engine', 'out/engine.json'], fence=['out/engine', 'out/engine.json'])
        keys = set()
        for name, paths in kept.items():
            flow = (ROOT / f'.github/workflows/engine-{name}.yml').read_text('utf-8')
            # By a label, or by a person with the right to write, never by itself.
            self.assertEqual(re.findall(r'^    if: (.+)$', flow, re.M), [f"github.event_name == 'workflow_dispatch' || github.event.label.name == 'engine-{name}'"]); self.assertIn('types: [labeled]', flow)
            self.assertEqual(re.findall(r'^  (\w+):$', flow.split('\npermissions:')[0].split('\non:\n')[1], re.M), ['pull_request', 'workflow_dispatch'])
            self.assertNotRegex(flow, r'secrets|: write')
            self.assertEqual([u for u in re.findall(r'uses: (\S+)', flow) if not re.fullmatch(r'[\w/-]+@[0-9a-f]{40}', u)], [])
            self.assertEqual(re.findall(r'^ +(out/\S+)$', flow, re.M), paths)
            keys |= set(re.findall(r'key: (.+)', flow))
            if name != 'build': self.assertIn('fail-on-cache-miss: true', flow); self.assertNotIn('build.ps1', flow)   # no build that nobody asked for
        self.assertEqual(len(keys), 1)   # the engine that answers is the one that was built
        out = json.loads((ROOT / 'engines/built.json').read_text('utf-8'))['left_out']   # nothing is tried with a part that the app does not have
        self.assertEqual(out, ['ggml-cpu-sapphirerapids.dll']); self.assertLessEqual(set(out), set(PLAN['files']))
        for script in ('build', 'engines/answer', 'engines/fence'): self.assertIn('.left_out) {', (ROOT / f'{script}.ps1').read_text('utf-8'))
        for script in ('run', 'build', 'answer', 'fence'): self.assertIn('. "$PSScriptRoot\\ordinary.ps1"', (ROOT / f'engines/{script}.ps1').read_text('utf-8'))
        guard = (ROOT / 'engines/ordinary.ps1').read_text('utf-8')
        self.assertLess(guard.index("$env:RUNNER_ENVIRONMENT -ne 'github-hosted') { throw"), guard.index('New-LocalUser'))


if __name__ == '__main__': unittest.main()
