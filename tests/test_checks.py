"""tools/tests.py, which runs all the others, with small files made up here."""
import ast, builtins, contextlib, io, os, pathlib, re, runpy, sys, tempfile, time, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
RUN = runpy.run_path(str(ROOT / 'tools' / 'tests.py'))
HEAD = 'import os, pathlib, subprocess, sys, tempfile, time, unittest\nclass T(unittest.TestCase):\n'


class Runner(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup); self.folder = pathlib.Path(folder.name)

    def run_all(self, listed=None, alone=(), limit=60, part=(1, 1), **files):
        for name, body in files.items(): (self.folder / f'test_{name}.py').write_text(HEAD + ''.join(f'    def test_{n}(self): {line}\n' for n, line in enumerate(body)) + ('    pass\n' if not body else ''), 'utf-8')
        said = io.StringIO()
        with contextlib.redirect_stdout(said): bad = RUN['main']({f'test_{n}': c for n, c in (listed or {n: len(b) for n, b in files.items()}).items()}, {f'test_{n}': '' for n in alone}, self.folder, 4, limit, part)
        return bad, said.getvalue()

    def test_what_is_there_is_listed(self):
        """Fails here and not first on Windows when a file is new or gone."""
        self.assertEqual(set(RUN['FILES']), {p.stem for p in (ROOT / 'tests').glob('test_*.py')})
        self.assertLessEqual(RUN['ALONE'].keys(), RUN['FILES'].keys())

    def test_the_shares_are_the_whole_list(self):
        """GitHub runs the shares at the same time. Each file is in exactly one, and the workflow starts every share once and the rest of the check once."""
        files, alone = list(RUN['FILES']), RUN['ALONE']
        for n in (1, 2, 3, 7): self.assertEqual(sorted(f for k in range(1, n + 1) for f in RUN['share'](files, alone, k, n)), sorted(files))
        self.assertEqual(RUN['share'](['a', 'b', 'c', 'd'], {'a': '', 'd': ''}, 1, 1), ['b', 'c', 'a', 'd'])
        for k, n in ((0, 2), (3, 2)):
            with self.assertRaises(ValueError): RUN['share'](files, alone, k, n)
        flow = (ROOT / '.github/workflows/check.yml').read_text('utf-8'); how = re.findall(r'how: (.*?)}', flow); shares = [tuple(map(int, s)) for s in re.findall(r'-Part tests -Share (\d+)/(\d+)}', flow)]
        n = len(shares); self.assertEqual(sorted(shares), [(k, n) for k in range(1, n + 1)]); self.assertEqual(len(how), n + 1); self.assertEqual(how.count('-Part app'), 1)
        self.assertIn('run: ./check.ps1 ${{ matrix.how }}\n', flow); self.assertIn('    needs: part\n    if: always()', flow); self.assertIn('RESULT: ${{ needs.part.result }}', flow); self.assertIn('run: test "$RESULT" = success\n', flow); self.assertNotIn('continue-on-error', flow)
        script = (ROOT / 'check.ps1').read_text('utf-8-sig'); self.assertEqual(script.count("if ($Part -ne 'tests')"), 1); self.assertEqual(script.count("if ($Part -ne 'app')"), 1); self.assertIn('tools\\tests.py 4 $Share; if ($LASTEXITCODE) { $bad++ }', script)

    def test_a_share_counts_its_own(self):
        """A file that is not there or not listed is said in every share, and one that ran too few tests in its own."""
        listed, files = dict(one=1, two=5, three=1, gone=1), dict(one=['pass'], two=['pass'], three=['pass'], new=['pass'])
        said = {k: [b.split(',')[0].partition(' ')[0] for b in self.run_all(listed, part=(k, 2), **files)[0]] for k in (1, 2)}
        self.assertEqual({k: [b for b in v if b[0] == 't'] for k, v in said.items()}, {1: ['test_gone.py', 'test_new.py'], 2: ['test_gone.py', 'test_new.py', 'test_two.py:']})

    def test_every_name_is_known(self):
        """Most of what needs Windows is skipped elsewhere, so a name that is missing there would show only on Windows."""
        for file in [p for folder in ('tests', 'tools', 'service', 'engines', 'parity', 'installer') for p in (ROOT / folder).glob('*.py')]:
            nodes = list(ast.walk(ast.parse(file.read_text('utf-8')))); known = set(dir(builtins)) | {'__file__'}
            for n in nodes:
                if isinstance(n, (ast.Import, ast.ImportFrom)): known |= {(a.asname or a.name).split('.')[0] for a in n.names}
                elif isinstance(n, (ast.FunctionDef, ast.ClassDef)): known.add(n.name)
                elif isinstance(n, ast.arg): known.add(n.arg)
                elif isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load): known.add(n.id)
                elif isinstance(n, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and n.name: known.add(n.name)
            with self.subTest(file.name): self.assertEqual(sorted({n.id for n in nodes if isinstance(n, ast.Name)} - known), [])

    def test_all_well(self):
        bad, said = self.run_all(one=['pass', 'self.skipTest("not here")'], two=['print("wörds 聊天")'])
        self.assertEqual(bad, []); self.assertIn('3 tests in 2 files', said); self.assertIn('wörds 聊天', said)

    def test_whatever_goes_wrong_counts(self):
        bad, said = self.run_all(dict(good=1, red=1, none=0, few=3, ended=1, gone=1), good=['pass'], red=['self.fail("made up")'], none=[], few=['pass'], ended=['os._exit(0)'], new=['pass'])
        self.assertEqual(sorted(b.split(',')[0] for b in bad), sorted(['test_gone.py is listed in tools/tests.py', 'test_new.py is not listed in tools/tests.py', 'test_red.py: exit code 1', bad[3], 'test_few.py: ran 1 tests', 'test_ended.py: ran no test at all', '4 tests ran']))
        self.assertRegex(bad[3], '^test_none.py: (exit code 5|ran no test at all)$'); self.assertIn('made up', said)
        for b in bad: self.assertIn('  FAIL  ' + b, said)

    def test_one_that_does_not_end_is_stopped_with_its_children(self):
        mark = self.folder / 'mark'
        child = f'import pathlib, time\nwhile True: pathlib.Path({str(mark)!r}).write_text(str(time.time())); time.sleep(.05)'
        began = time.monotonic()
        bad, said = self.run_all(limit=8, hangs=[f'subprocess.Popen([sys.executable, "-B", "-c", {child!r}]); time.sleep(100)'], good=['pass'])
        self.assertLess(time.monotonic() - began, 40); self.assertEqual(bad[0], 'test_hangs.py: did not end within 8 seconds and was stopped'); self.assertIn('test_0 (test_hangs.T', said)   # so it is known which test it was
        time.sleep(.5); last = mark.read_text(); time.sleep(.5); self.assertEqual(mark.read_text(), last)

    def test_a_folder_of_its_own_and_one_after_the_other(self):
        note = f'pathlib.Path({str(self.folder)!r}, tempfile.gettempdir().replace(os.sep, "_").replace(":", "_")[-20:] + ".note").write_text(f"{{time.time()}} "); time.sleep(.4); p = next(pathlib.Path({str(self.folder)!r}).glob(tempfile.gettempdir().replace(os.sep, "_").replace(":", "_")[-20:] + ".note")); p.write_text(p.read_text() + str(time.time()))'
        bad, said = self.run_all(alone=('c', 'd'), a=[note], b=[note], c=[note], d=[note])
        self.assertEqual(bad, [], said)
        times = {p.stem[-1]: [float(x) for x in p.read_text().split()] for p in self.folder.glob('*.note')}
        self.assertEqual(times.keys(), set('abcd'))
        self.assertLess(max(times['a'][1], times['b'][1]), times['c'][0]); self.assertLess(times['c'][1], times['d'][0])


if __name__ == '__main__': unittest.main()
