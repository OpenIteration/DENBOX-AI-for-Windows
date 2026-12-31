import copy, json, pathlib, re, runpy, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
check = runpy.run_path(str(ROOT / 'parity' / 'check.py'))
data = json.loads((ROOT / 'parity' / 'parity.json').read_text('utf-8'))
examples = {p.stem: json.loads(p.read_text('utf-8')) for p in (ROOT / 'parity' / 'examples').glob('*.json')}


class Parity(unittest.TestCase):
    def test_table_is_complete(self):
        self.assertEqual(check['problems'](data), [])

    def test_missing_double_and_unknown_ids(self):
        for change, said in ((lambda r: r.pop(0), 'F01: no row'), (lambda r: r.append(copy.deepcopy(r[0])), 'F01: 2 rows'),
                             (lambda r: r.append(dict(copy.deepcopy(r[0]), id='F99')), 'F99: not in the Mac inventory')):
            changed = copy.deepcopy(data)
            change(changed['rows'])
            self.assertTrue(any(p.startswith(said) for p in check['problems'](changed)), said)

    def test_other_schema(self):
        self.assertTrue(check['problems'](dict(data, schema=2)))

    def test_examples(self):
        self.assertEqual({n: e['windows']['result'] for n, e in examples.items()},
                         dict(passing='verified', partial='partial', blocked='blocked', unavailable='unavailable'))
        for name, row in examples.items(): self.assertEqual(check['row_problems'](row), [], name)

    def test_no_rounding_up(self):
        for field in ('evidence', 'fixture'):
            row = copy.deepcopy(examples['passing'])
            (row['windows'] if field == 'evidence' else row)[field] = None
            self.assertTrue(check['row_problems'](row), field)
        self.assertTrue(check['row_problems'](dict(examples['passing'], gaps='Still open.')))
        self.assertTrue(check['row_problems'](dict(examples['blocked'], gaps='')))

    def test_without_evidence_a_row_says_unbuilt_or_unproven(self):
        for row in data['rows']:
            w = row['windows']
            with self.subTest(row['id']): self.assertTrue(w['evidence'] or w['result'] == 'unbuilt' and row['gaps'].startswith('Windows: not built') or w['result'] == 'untested' and 'unproven on Windows' in row['gaps'])
        for result, gaps in (('unbuilt', 'Windows: something.'), ('untested', 'Windows: something.'), ('untested', 'Windows: not built.')):
            row = copy.deepcopy(examples['partial']); row['windows'].update(result=result, evidence=None)
            self.assertTrue(check['row_problems'](dict(row, gaps=gaps)), (result, gaps))
        for result, gaps in (('unbuilt', 'Windows: not built.'), ('untested', 'Windows: unproven on Windows.')):
            row = copy.deepcopy(examples['partial']); row['windows'].update(result=result, evidence=None)
            self.assertEqual(check['row_problems'](dict(row, gaps=gaps)), [], (result, gaps))
            row['windows']['evidence'] = 'a run'; self.assertTrue(check['row_problems'](dict(row, gaps=gaps)), result)

    def test_the_audit_is_the_table(self):
        audit = runpy.run_path(str(ROOT / 'parity' / 'audit.py'))
        self.assertEqual(audit['AUDIT'].read_text('utf-8'), audit['render'](data), 'run python -X utf8 parity/audit.py')

    def test_the_abilities_are_the_table(self):
        """The list for the built-in engine is made from the rows with a run, in the form that enginectx.py of the Mac app reads, and for this version."""
        A = runpy.run_path(str(ROOT / 'parity/abilities.py')); text = A['BOOK'].read_text('utf-8'); v = json.loads(text); version = re.search(r'<Version>([\d.]+)<', (ROOT / 'Common.props').read_text('utf-8'))[1]
        self.assertEqual(text, A['make'](data, version, v), 'run python -X utf8 parity/abilities.py --write')
        need = dict(id=str, kind=str, name=str, about=str, text=str, words=str, of=list, on=list, net=bool, source=str); self.assertEqual((v['v'], v['app'], {*v}), (1, version, {'v', 'app', 'about', 'lines', 'gone', 'events', 'plain', 'also'}))
        for r in v['lines']: self.assertEqual({k: type(x) for k, x in r.items()}, need); self.assertEqual(r['on'], ['windows']); self.assertLessEqual(len(r['about']), 160)

    def test_the_engine_reads_the_help_of_windows(self):
        """The words that the app shows, and no article that only describes the Mac app. Everything else in the list is for whoever makes the app."""
        A = runpy.run_path(str(ROOT / 'parity/abilities.py')); rows = {r['id']: r for r in json.loads(A['BOOK'].read_text('utf-8'))['lines'] if r['kind'] == 'help'}; self.assertEqual([*rows.values()], A['helped']())
        self.assertLessEqual({'help.windows-start', 'help.windows-not-yet', 'help.disk-full', 'help.engine-missing', 'help.program-silent'}, rows.keys()); self.assertFalse({'help.voice', 'help.microphone', 'help.safe-mode', 'help.restore-waiting'} & rows.keys())
        self.assertIn('protection program', rows['help.engine-missing']['text']); self.assertTrue(rows['help.engine-failing']['text'].startswith('Restart AI Engine and Verify Model Files do not work on Windows yet.'))
        for r in rows.values(): self.assertNotRegex(r['text'], r'this Mac\b|macOS|\[\[|⌘', r['id'])
        self.assertEqual(A['js']("[{id: 'a', words: 'it\\'s, b: c',}, /* no */]".replace(' /* no */', '')), [dict(id='a', words="it's, b: c")])

    def test_nothing_is_an_ability_without_a_run(self):
        A = runpy.run_path(str(ROOT / 'parity/abilities.py')); ran = {r['id'] for r in data['rows'] if r['windows']['evidence']}
        self.assertLessEqual(A['SAYS'].keys(), ran); self.assertEqual({r['source'].split('#')[1].split(',')[0] for r in json.loads(A['BOOK'].read_text('utf-8'))['lines'] if r['kind'] != 'help'}, ran - A['NOT'].keys())
        for change, said in ((lambda r: r['windows'].update(result='untested'), 'no run on Windows used it'), (lambda r: r['windows'].update(evidence='it worked'), 'names no run'), (lambda r: r['windows'].update(evidence='run 59999999999'), 'names no run'), (lambda r: r.update(id='X99'), 'does not say what it means')):
            changed = copy.deepcopy(data); change(changed['rows'][0])
            with self.subTest(said), self.assertRaisesRegex(SystemExit, said): A['make'](changed, '1.0')
        less = json.loads(A['make'](data, '1.0', dict(lines=[dict(id='feature.old', name='An old one')], gone=[['feature.older', 'An older one']]))); self.assertEqual(less['gone'], [['feature.old', 'An old one'], ['feature.older', 'An older one']])

    def test_claimed_files_must_exist(self):
        self.assertTrue(any('does not exist' in p for p in check['row_problems'](examples['passing'], ROOT)))


if __name__ == '__main__': unittest.main()
