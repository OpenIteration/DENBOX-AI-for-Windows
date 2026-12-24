import copy, json, pathlib, runpy, unittest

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

    def test_claimed_files_must_exist(self):
        self.assertTrue(any('does not exist' in p for p in check['row_problems'](examples['passing'], ROOT)))


if __name__ == '__main__': unittest.main()
