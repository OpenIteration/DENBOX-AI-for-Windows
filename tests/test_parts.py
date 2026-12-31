"""The check of the finished app finds a file nobody knows, a missing licence and a missing part. The app here is made of empty files."""
import fnmatch, hashlib, importlib, io, json, pathlib, platform, re, runpy, shutil, sys, tempfile, unittest, unittest.mock

import pypdf   # a part of the app

ROOT = pathlib.Path(__file__).resolve().parent.parent
P = runpy.run_path(str(ROOT / 'tools/parts.py'))
R = runpy.run_path(str(ROOT / 'tools/replaced.py'))

PIECE = 'A = 1\n\n\n# from elsewhere\n# two lines\ndef is_followed_by_binary_data(stream, length=10):\n    return 7\n\n\ndef after(): return 2\n'


class Parts(unittest.TestCase):
    def setUp(self):
        self.app = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.app)
        engine = ['engine/' + n for n in P['BUILT']['files'] if n not in P['BUILT']['left_out']]
        for name in [*P['MAY'], *engine, 'service/routes.py']: self.new(name)
        for part in P['PARTS']:
            for name in [s for s in part['ships'] if '*' not in s] + part['texts']:
                self.new(name)
                with (self.app / name).open('a', encoding='utf-8') as f: f.write('\n'.join(part.get('names', [])) + '\n')

        (self.app / R['FILE']).write_bytes(R['with_ours'](PIECE).encode())
        self.engine()

    def engine(self, **items):
        """A tiny built-in engine, as complete as that of a release."""
        to = self.app / 'builtin'; shutil.rmtree(to, True); P['B']['made_up'](to, 1); m = json.loads((to / 'manifest.json').read_text('utf-8'))
        for n, f in dict(instructions='instructions.txt', abilities='abilities.json').items():
            (to / f).write_text(n); m['items'][n] = dict(file=f, bytes=len(n), sha256=hashlib.sha256(n.encode()).hexdigest())
        (to / 'manifest.json').write_text(json.dumps(m), 'utf-8'); return to

    def test_a_release_has_its_built_in_engine(self):
        self.assertEqual(P['withheld'](self.app), []); self.assertIn('Qwen3 4B Q4_K_M, the model of the built-in engine\n    Licence: Apache-2.0, Copyright 2025 Alibaba Cloud\n    Text: builtin/LICENSE\n', P['notices'](self.app))
        to = self.app / 'builtin'; file = next(to.glob('*.gguf')); raw = file.read_bytes()
        for wrong, said in ((raw[:-1], 'size'), (raw[:-1] + b'x', 'changed')): file.write_bytes(wrong); self.assertEqual(P['withheld'](self.app), ['the built-in engine is not whole: ' + said])
        file.unlink(); self.assertEqual(P['withheld'](self.app), ['the built-in engine is not whole: missing'])
        for n in ('instructions', 'abilities'):
            self.engine(); m = json.loads((to / 'manifest.json').read_text('utf-8')); m['items'][n] = None; (to / 'manifest.json').write_text(json.dumps(m)); self.assertIn('are not there', P['withheld'](self.app)[0])
        self.engine(); (to / 'LICENSE').write_text('Apache License'); self.assertEqual(P['withheld'](self.app), ['the licence text of Qwen3 4B is missing or changed'])
        self.engine(); self.new('builtin/other.gguf'); self.assertEqual([p.split(': ')[1] for p in P['problems'](self.app)], ['builtin/other.gguf'])
        shutil.rmtree(to); self.assertEqual((P['problems'](self.app), P['withheld'](self.app)), ([], ['the built-in engine is not in it'])); self.assertNotIn('built-in', P['notices'](self.app))   # a build for tests may be without it

    def test_the_piece_of_pypdf_is_our_own(self):
        file = self.app / R['FILE']
        text = file.read_text('utf-8')
        self.assertEqual(R['with_ours'](text), text)   # a second time changes nothing
        self.assertTrue(text.startswith('A = 1\n\n\n# Changed by DENBOX AI')); self.assertTrue(text.endswith('\n\n\ndef after(): return 2\n')); self.assertNotIn('elsewhere', text)
        for other in (PIECE, 'A = 1\n', 'def'):
            file.write_text(other, 'utf-8', newline='')
            self.assertEqual(P['problems'](self.app), ['pypdf: the piece in tools/replaced.py is not our own version'])
        with self.assertRaisesRegex(ValueError, 'look at the new version'): R['with_ours']('A = 1\n')
        real = pathlib.Path(pypdf.__file__).with_name('generic') / '_image_inline.py'
        new = {}
        exec(compile(R['with_ours'](real.read_text('utf-8')).replace('from ..', 'from pypdf.').replace('from ._', 'from pypdf.generic._'), 'new', 'exec'), new)
        self.assertIn('pypdf has already read', new[R['NAME']].__doc__)
        if sys.platform == 'win32': self.assertEqual(R['with_ours'](real.read_text('utf-8')), real.read_text('utf-8'))   # the app that was built has it

    def test_where_a_picture_in_a_page_ends(self):
        inline = importlib.import_module('pypdf.generic._image_inline')
        def kept(after):
            """How many bytes pypdf takes for the picture `\\1\\2 `, when this comes after its EI. pypdf reads the first sign itself."""
            with unittest.mock.patch.object(inline, R['NAME'], R[R['NAME']]): return len(inline.extract_inline_default(io.BytesIO(b'\1\2 EI ' + after + b' EI Q ')))
        for page in (b'Q\n', b'\nQ q 1 0 0 1 0 0 cm', b'\r\nEMC\n', b'BT /F1 12 Tf (a) Tj ET', b'/Im1 Do', b'/Span<</MCID 0>>BDC', b'-.5 0 l', b'1 0 0 rg', b'12 0 l', b'0.5 g', b'[3 5] 0 d', b'% remark', b'f*\n', b'BI /W 1', b'T* ', b'h S'):
            self.assertEqual(kept(page), 3, page)
        for picture in (b'\xff\xd8\xff', b'\x01\x02\x03', b'12\xfe4', b'abc def', b'Qx', b'q\x80', b'[\xff', b'~~~', b'- ', b'EMCx'): self.assertEqual(kept(picture), 7 + len(picture), picture)
        w, out = pypdf.PdfWriter(), io.BytesIO()   # a whole file: a picture whose bytes hold " EI " and words in the middle, then text
        page = w.add_blank_page(300, 300)
        name = pypdf.generic.NameObject
        font = pypdf.generic.DictionaryObject({name('/Type'): name('/Font'), name('/Subtype'): name('/Type1'), name('/BaseFont'): name('/Helvetica')})
        page[name('/Resources')] = pypdf.generic.DictionaryObject({name('/Font'): pypdf.generic.DictionaryObject({name('/F1'): font})})
        content = pypdf.generic.StreamObject()
        content.set_data(b'q BI /W 4 /H 4 /BPC 8 /CS /G ID \x01\x02 EI \x03 Q BT /F1 12 Tf 20 100 Td (Inside it) Tj ET \x04 EI Q BT /F1 12 Tf 20 200 Td (After the picture) Tj ET')
        page[name('/Contents')] = w._add_object(content)
        w.write(out)
        with unittest.mock.patch(f'pypdf.generic._image_inline.{R["NAME"]}', R[R['NAME']]):
            self.assertEqual(pypdf.PdfReader(io.BytesIO(out.getvalue())).pages[0].extract_text(), 'After the picture')

    def new(self, name):
        (self.app / name).parent.mkdir(parents=True, exist_ok=True)
        (self.app / name).touch()

    def test_only_files_that_were_looked_at(self):
        news = ['licences/x.txt', 'runtime/Lib/site-packages/other/__init__.py', 'runtime/DLLs/_other.pyd', 'runtime/Lib/venv/scripts/nt/python.exe', 'service/other.py', 'upstream/vendor/other.min.js', 'engine/ggml-cpu-other.dll']
        for name in news: self.new(name)
        self.assertEqual(sorted(p.split(': ')[1] for p in P['problems'](self.app)), sorted(news))
        self.assertIn('Lib\\venv,', (ROOT / 'build.ps1').read_text('utf-8'))

    def test_a_new_version_is_read_first(self):
        part = next(p for p in P['PARTS'] if p['name'] == 'pypdf')
        with unittest.mock.patch.dict(part, version='7.4.0'): found = P['problems'](self.app)
        self.assertEqual(found, ['pypdf 7.4.0: its files were read in version 7.3.1. Look at what is new, then change `read`'])
        self.assertEqual([p['name'] for p in P['PARTS'] if 'read' in p], ['pypdf', 'Python', 'llama.cpp, the model engine'])

    def test_a_notice_from_a_package_is_named(self):
        self.new('licences/notice-system.memory.txt')
        self.assertEqual(P['problems'](self.app), [])
        self.assertIn('Text: licences/dotnet-maintenance-packages.txt, licences/notice-system.memory.txt\n', P['notices'](self.app))

    def test_complete(self): self.assertEqual((P['problems'](self.app), P['problems'](self.app, True)), ([], []))

    def test_a_release_names_the_program_that_made_the_installer(self):
        self.assertIn('Inno Setup 6.7.1', P['notices'](self.app))
        (self.app / 'licences/inno-setup.txt').unlink()
        self.assertNotIn('Inno Setup', P['notices'](self.app))
        self.assertEqual(P['problems'](self.app), [])
        self.assertEqual(P['problems'](self.app, True), ['Inno Setup: nothing of it is there', 'Inno Setup: licence text licences/inno-setup.txt is missing'])

    def test_unknown_file(self):
        (self.app / 'runtime/DLLs/other.dll').write_bytes(b'')
        self.assertEqual(P['problems'](self.app), ['belongs to no part: runtime/DLLs/other.dll'])

    def test_missing_licence_and_part(self):
        (self.app / 'licences/webview2.txt').unlink()
        (self.app / 'runtime/DLLs/sqlite3.dll').unlink()
        self.assertEqual(P['problems'](self.app), ['SQLite, in Python: nothing of it is there', 'Microsoft.Web.WebView2: licence text licences/webview2.txt is missing'])

    def test_without_an_engine(self):
        shutil.rmtree(self.app / 'engine')
        self.assertEqual(P['problems'](self.app), [])
        self.assertEqual(P['withheld'](self.app)[0], 'there is no model engine in it')
        self.assertNotIn('llama', P['notices'](self.app))

    def test_the_engine_is_the_one_we_built(self):
        plan, built = (json.loads((ROOT / f'engines/{n}.json').read_text('utf-8')) for n in ('build', 'built'))
        self.assertEqual(set(built['files']), set(plan['files']))
        self.assertEqual([built[k] for k in ('version', 'build', 'commit')], [plan[k] for k in ('version', 'build', 'commit')])
        self.assertEqual(built['runtime'], 'none')   # no code of Microsoft's C++ runtime is in it: llvm-mingw built it
        for name in plan['files']: self.assertRegex(P['owner']('engine/' + name), '^(llama.cpp|LLVM|Parts inside llama.cpp)', name)
        options = ' '.join(o for group in plan['options'].values() for o in group)
        self.assertIn('CMAKE_C_COMPILER=x86_64-w64-mingw32-clang ', options)
        self.assertNotRegex(options, r'(?i)msvc|MultiThreaded|ucrt\.lib|libucrt')

    def test_files_of_microsoft_are_not_given_out(self):
        def found(): return [f.split(': ')[1] for f in P['withheld'](self.app)]
        self.assertNotIn('give_out', P['MICROSOFT'])   # nothing can be switched on: no file of the runtime, and no engine with its code
        self.assertNotIn('with Python', P['MICROSOFT'])
        self.assertEqual(found(), [])
        for name in ('runtime/vcruntime140.dll', 'runtime/vcruntime140_1.dll', 'engine/MSVCP140.dll'):
            self.new(name)
            self.assertEqual(found(), [name]); self.assertIn(f'belongs to no part: {name}', P['problems'](self.app))
            (self.app / name).unlink()
        self.assertEqual([n for n in P['MAY'] if any(fnmatch.fnmatchcase(n.rsplit('/', 1)[-1].lower(), p) for p in P['MICROSOFT']['files'])], [])
        unsaid = {k: v for k, v in P['BUILT'].items() if k != 'runtime'}
        for built in (unsaid | dict(runtime='linked'), unsaid):   # a list that does not say so counts as one with the code inside
            with unittest.mock.patch.dict(P['BUILT'], built, clear=True):
                self.assertEqual(P['withheld'](self.app), ['may not be given out, see "microsoft" in parts.json: the model engine, which has code of Microsoft\'s C++ runtime inside'])
        self.assertLessEqual(set(json.loads((ROOT / 'engines/build.json').read_text('utf-8'))['never needed']), set(P['MICROSOFT']['files']))
        build = (ROOT / 'build.ps1').read_text('utf-8')   # the two files that Python's publisher puts beside python.exe are taken out
        for name in ('vcruntime140.dll', 'vcruntime140_1.dll'): self.assertRegex(build, rf'(?m)^Remove-Item .*[ ,]{re.escape(name)}[, ]')

    def test_the_terms_for_the_code_inside_python(self):
        """Python's notice, unchanged, in the file that the installer shows before anything is installed and that lies beside the app, also in the ZIP."""
        terms, notice = ((ROOT / n).read_text('utf-8') for n in ('installer/TERMS.txt', 'licences/texts/python/crtlicense.txt'))
        self.assertIn(notice.strip('\n'), terms)
        for said in ('BY INSTALLING OR USING DENBOX AI, OR BY PASSING IT ON, YOU AGREE', 'you require the distributors and the end users', 'Microsoft\'s trademarks', 'malicious, deceptive or unlawful', 'other than Microsoft operating systems', 'notice in it'):
            self.assertIn(said, terms)
        terms.encode('ascii')
        self.assertIn('\nLicenseFile={#App}\\TERMS.txt\n', (ROOT / 'installer/DENBOX.iss').read_text('utf-8'))
        self.assertIn('installer\\TERMS.txt out\\app', (ROOT / 'build.ps1').read_text('utf-8'))
        (self.app / 'TERMS.txt').unlink()
        self.assertIn('TERMS.txt is missing', P['withheld'](self.app)[0])
        self.assertIn('Python: licence text TERMS.txt is missing', P['problems'](self.app))

    def test_every_start_of_python_keeps_the_app_clean(self):
        # Without -B, Python keeps its translated files beside its library. Then the finished app is no longer made of the files on its list.
        # The scripts in engines use the Python of GitHub's machine, never the app's.
        start = r"""\[sys\.executable,[^\]]*|(?:& |AsThem )\$py [^;|]*|Net48\.Start\(paths\.Python, [^;]*"""
        found = {}
        for p in ROOT.rglob('*'):
            name = p.relative_to(ROOT).as_posix()
            if p.suffix not in ('.py', '.ps1', '.cs') or name.startswith(('out/', 'upstream/', '.git/')) or (name.startswith('engines/') and p.suffix == '.ps1'): continue
            for line in re.findall(start, p.read_text('utf-8-sig')): found[name] = found.get(name, 0) + 1; self.assertRegex(line, r"""["' ]-B["' ]""", name)
        self.assertEqual((found['host/Service.cs'], found['tests/host/Checks.cs'], found['build.ps1'], found['engines/measure.py'], found['engines/fence.py']), (1, 3, 7, 1, 1))
        self.assertGreater(found['check.ps1'], 6)

    def test_nothing_else_makes_files_to_give_out(self):
        # The refusal is in build.ps1 -Release, and package.ps1 begins with it. A new way to pack or publish must go through it and be added here on purpose.
        scripts = [p for p in ROOT.rglob('*') if p.suffix in ('.ps1', '.py', '.yml', '.csproj', '.props') and not {'out', 'upstream', 'tests', '.git'} & set(p.relative_to(ROOT).parts)]
        self.assertGreater(len(scripts), 12)
        ours = [ROOT / n for n in ('package.ps1', 'installer/check.ps1', 'tools/package.py')]
        for p in scripts:
            if p not in ours: self.assertNotRegex(p.read_text('utf-8-sig'), r'(?i)Compress-Archive|gh(\.exe)? release|contents: write|makeappx|signtool|\biscc\b|\bwix\b|makensis|dotnet publish|CreateFromDirectory', p.name)
        for p in ours: self.assertNotRegex(p.read_text('utf-8'), r'(?i)gh(\.exe)? release|https?://')   # nothing leaves this machine
        kept = {p.name: re.findall(r'(?s)upload-artifact.*?path: (.*?)\n +retention', p.read_text('utf-8')) for p in (ROOT / '.github/workflows').glob('*.yml')}
        self.assertEqual({n: ' '.join(k).split() for n, k in kept.items()}, {'check.yml': ['out/evidence'], 'engine-answer.yml': ['out/engine-answer.txt'], 'commands.yml': ['out/engine-answer.txt', 'out/desk'], 'engine-fence.yml': ['out/engine-fence.txt'], 'engine-second.yml': ['out/engine-second.txt'], 'engine-package.yml': ['out/package'], 'engine-build.yml': ['|', 'out/engine.json', 'out/engine-log.txt'], 'engines.yml': ['|', 'out/engines/results/*.json', 'out/engines/results/*.txt'], 'window.yml': ['out/window'],
            'package.yml': ['|', 'out/dist/*-Setup.exe', 'out/dist/*-Setup-*.bin', 'out/dist/*.zip', 'out/dist/*.zip.*', 'out/dist/SHA256SUMS.txt', 'out/package']})
        script = (ROOT / 'package.ps1').read_text('utf-8')
        self.assertLess(script.index('build.ps1 -Release'), script.index('package.py zip'))
        self.assertNotIn('-Test', script)
        self.assertIn("if ($Publish) { 'publish' } elseif ($Release) { 'release' }", (ROOT / 'build.ps1').read_text('utf-8'))

    def test_nothing_runs_on_a_tag(self):
        """A person makes a release by hand: a tag starts nothing, and no workflow makes a release or a tag."""
        flows = sorted((ROOT / '.github/workflows').glob('*.yml'))
        self.assertGreater(len(flows), 4)
        for f in flows:
            text = f.read_text('utf-8')
            on = text.split('\non:\n')[1].split('\npermissions:')[0]
            self.assertLessEqual(set(re.findall(r'^  (\w+):', on, re.M)), {'push', 'pull_request', 'workflow_dispatch'}, f.name)
            if '  push:' in on: self.assertIn('  push:\n    branches: [main]\n', on, f.name)
            self.assertNotRegex(text, r'(?i)\btags\b|gh release|git tag|git push|upload-release|create-release', f.name)

    def test_no_workflow_may_write_or_needs_a_secret(self):
        for f in (ROOT / '.github/workflows').glob('*.yml'):
            text = f.read_text('utf-8')
            self.assertIn('\npermissions:\n  contents: read\n', text, f.name)
            self.assertNotRegex(text, r'secrets|github\.token|GITHUB_TOKEN|GH_TOKEN|: write|pull_request_target', f.name)
            self.assertNotRegex(text, r'out/app\b' if f.name == 'package.yml' else r'out/(dist|app)\b', f.name)   # one workflow keeps the files to give out

    def test_the_workflow_that_keeps_the_files_to_give_out(self):
        """Only a person starts it, on main. It publishes nothing, and keeps the files only after they were made strictly and tried."""
        text = (ROOT / '.github/workflows/package.yml').read_text('utf-8')
        self.assertEqual(re.findall(r'^  (\w+):$', text.split('\npermissions:')[0].split('\non:\n')[1], re.M), ['workflow_dispatch'])
        self.assertIn("    if: github.ref == 'refs/heads/main'\n", text)
        steps = [text.index(s) for s in ('fail-on-cache-miss: true', 'run: ./package.ps1 -Publish ', 'run: ./installer/check.ps1\n', 'name: download\n', 'if: always()')]
        self.assertEqual(steps, sorted(steps))
        self.assertEqual((text.count('retention-days: 7\n'), text.count('retention-days:'), text.count('if: always()')), (2, 2, 1))   # the download is not kept after a failure
        self.assertNotRegex(text, r'(?i)continue-on-error|gh\.?(exe)? |api\.github')

    @unittest.skipUnless(sys.platform == 'win32', 'Python for Windows says which tools built it')
    def test_the_runtime_is_new_enough_for_python(self):
        needed = [int(n) for n in re.search(r'Needed = new\((\d+), (\d+)\)', (ROOT / 'host/VisualC.cs').read_text('utf-8')).groups()]
        built = int(re.search(r'MSC v\.19(\d\d)', platform.python_compiler())[1])
        print(f'  info  {platform.python_compiler()}')
        self.assertLessEqual([14, built], needed)

    def test_texts_are_the_named_ones(self):
        listed = {'licences/texts/' + n: t['sha256'] for n, t in json.loads((ROOT / 'licences/index.json').read_text('utf-8'))['texts'].items()}
        self.assertEqual({p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT / 'licences/texts').rglob('*') if p.is_file()}, listed)
        self.assertLessEqual(set(listed), {t for part in P['PARTS'] for t in part['texts']})

    def test_what_others_wrote_inside_python_has_its_own_text(self):
        for name, said in (('DLLs/unicodedata.pyd', 'Unicode'), ('Lib/stringprep.py', 'Unicode'), ('Lib/importlib/metadata/_itertools.py', 'more-itertools'), ('Lib/profile.py', 'Disney')):
            self.assertIn(said, P['owner']('runtime/' + name), name)

    def test_our_own_code_names_no_other_origin(self):
        """Code taken over from somebody else belongs into parts.json with its licence, not into our files."""
        says = re.compile(r"""(?i)\b(port(ed)?|adapted|copied|taken|derived|borrowed|translated|based)\s+(of|from|on)\b[^\n]{0,60}(https?://|github|stack ?overflow|gist)|\b(gpl|agpl|lgpl|cc[- ]by|spdx-license)|stackoverflow\.com|(github|gitlab)\.com/[\w.-]+/[\w.-]+/blob/""")
        kinds, found, seen = ('.py', '.cs', '.ps1', '.iss', '.js', '.css', '.html', '.csproj', '.props'), [], 0
        for p in sorted(ROOT.rglob('*')):
            name = p.relative_to(ROOT).as_posix()
            if p.suffix not in kinds or name.startswith(('out/', '.git/', 'upstream/vendor/', 'tests/')) or '/obj/' in name: continue
            seen += 1
            found += [f'{name}: {m[0]}' for m in says.finditer(p.read_text('utf-8-sig'))]
        self.assertGreater(seen, 90)
        # A file that has its own part there, with its licence and exactly the address that it names, is what this asks for.
        taken = {n: p for p in P['PARTS'] for n in p['ships'] if n.startswith('service/') and '*' not in n}
        for name, part in taken.items():
            text = (ROOT / name).read_text('utf-8')
            self.assertEqual(P['owner'](name), part['name'])
            self.assertTrue(part['texts'] and part['licence'] in text.replace('Apache License 2.0', 'Apache-2.0'), name)
            address, commit = part['source'].split('/tree/')
            self.assertEqual((address in text, commit in text), (True, True), name)
        self.assertEqual(set(taken), {'service/skydive.py'})
        self.assertEqual([f for f in found if f.split(':')[0] not in taken], [])
        for line in ('# adapted from https://github.com/a/b', '// see https://stackoverflow.com/a/1', '# SPDX-License-Identifier: GPL-3.0'): self.assertRegex(line, says)

    def test_every_other_text_is_fetched_or_copied(self):
        """A text outside licences/texts comes from a download: by itself, or out of one."""
        build, fetched = (ROOT / 'build.ps1').read_text('utf-8'), {p.get('file') for p in P['PARTS']}
        for t in {t for p in P['PARTS'] for t in p['texts'] if t.startswith('licences/') and not t.startswith('licences/texts/')}:
            if t not in fetched: self.assertRegex(build, r'Copy-Item out\\\S+ out\\app\\' + re.escape(t.replace('/', '\\')) + r'\n', t)
        self.assertNotIn('out\\sdk\\LICENSE', build)   # Microsoft's own terms for the SDK, which does not ship

    def test_pins(self):
        for part in P['PARTS']:
            if 'url' in part:
                self.assertRegex(part['hash'], {'SHA256': '^[0-9a-f]{64}$', 'SHA512': '^[0-9a-f]{128}$'}[part['algorithm']])
                self.assertTrue(part['url'].startswith('https://'))
        parts = {p['name']: p for p in P['PARTS']}
        versions = {n: p.get('version') for n, p in parts.items()}
        self.assertEqual(json.loads((ROOT / 'global.json').read_text())['sdk'], dict(version=versions['.NET SDK'], rollForward='disable'))
        # NuGet gets no address at all, only the folder with the packages of this list.
        packages = {n: p for n, p in parts.items() if p.get('file', '').startswith('packages/')}
        for n, p in packages.items():
            self.assertEqual(p['file'], f'packages/{n}.{p["version"]}.nupkg'.lower())
            self.assertEqual(p['url'], f'https://api.nuget.org/v3-flatcontainer/{n}/{p["version"]}/{n}.{p["version"]}.nupkg'.lower())
        named = {}
        for file in ('Common.props', 'host/DenboxAI.csproj', 'tests/host/Checks.csproj'): named |= dict(re.findall('<PackageReference Include="([^"]+)" Version="([^"]+)"', (ROOT / file).read_text('utf-8')))
        self.assertEqual(named, {n: f'[{packages[n]["version"]}]' for n in ('Microsoft.Web.WebView2', 'System.Text.Json', 'Microsoft.NETFramework.ReferenceAssemblies')})
        self.assertRegex((ROOT / 'NuGet.config').read_text('utf-8'), r'(?s)<packageSources>\s*<clear />\s*</packageSources>')
        self.assertIn('restore $p[0] --source "$Cache\\packages"', (ROOT / 'build.ps1').read_text('utf-8'))
        for file in (ROOT / '.github/workflows').glob('*.yml'):
            for use in re.findall(r'uses: (\S+)', file.read_text('utf-8')): self.assertRegex(use, '^actions/[a-z-]+(/[a-z]+)?@[0-9a-f]{40}$', file.name)


if __name__ == '__main__': unittest.main()
