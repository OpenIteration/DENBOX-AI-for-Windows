"""Checks parity.json: every Mac feature has one row, and no row claims more than its evidence.   python parity/check.py"""
import collections, json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
SCHEMA = 1
MAC = {'F%02d' % n for n in range(1, 40)}   # the Mac feature inventory; a new feature there is added here and as a row
RESULTS = {'unbuilt', 'untested', 'partial', 'implemented', 'verified', 'blocked', 'unavailable'}
KEYS = {'id', 'feature', 'covers', 'mac', 'windows', 'fixture', 'cards', 'gaps'}
SIDE = {'files', 'result', 'evidence'}
# What the table has to cover, each by at least one row.
TOPICS = set('''chats search branching comparison projects prompts assistants files ocr citations legal voice media models workspace
terminal coding computer browser extensions help performance diagnostics backups restore privacy keyboard accessibility'''.split())


def row_problems(row, root=None):
    """What is wrong with one row. With a root folder, the files of a Windows row that claims something must exist."""
    if not isinstance(row, dict) or set(row) != KEYS or any(not isinstance(row[s], dict) or set(row[s]) != SIDE for s in ('mac', 'windows')):
        return ['has missing or unknown fields']
    out, w = [], row['windows']
    for side in ('mac', 'windows'):
        s = row[side]
        if s['result'] not in RESULTS: out.append(f'{side}: unknown result {s["result"]!r}')
        if not s['files']: out.append(f'{side}: names no file')
        if s['result'] in ('verified', 'partial', 'implemented') and not s['evidence']: out.append(f'{side}: {s["result"]} without evidence')
    if w['result'] == 'verified' and (not row['fixture'] or row['gaps']): out.append('windows: verified needs a shared fixture and no open gap')
    if w['result'] != 'verified' and not row['gaps']: out.append('windows: the gap is not described')
    # A row without evidence for Windows says which of two things it is: not there, or there and never seen there.
    if w['result'] == 'unbuilt' and (w['evidence'] or not str(row['gaps']).startswith('Windows: not built')): out.append('windows: unbuilt has no evidence, and the gap begins with "Windows: not built"')
    if w['result'] == 'untested' and (w['evidence'] or 'unproven on windows' not in str(row['gaps']).lower()): out.append('windows: untested has no evidence, and the gap says "unproven on Windows"')
    if not row['cards']: out.append('has no owner card')
    if root and w['result'] in ('partial', 'implemented', 'verified'):
        out += [f'{f} does not exist' for f in w['files'] + ([row['fixture']] if row['fixture'] else []) if not (root / f).exists()]
    return out


def problems(data, root=HERE.parent):
    rows = data.get('rows', [])
    ids = collections.Counter(r.get('id') for r in rows)
    out = [] if data.get('schema') == SCHEMA else [f'schema is {data.get("schema")!r}, expected {SCHEMA}']
    out += [f'{i}: no row' for i in sorted(MAC - set(ids))] + [f'{i}: {n} rows' for i, n in ids.items() if n > 1]
    out += [f'{i}: not in the Mac inventory; rows added here are named X01, X02 ...' for i in ids if i not in MAC and not str(i).startswith('X')]
    out += [f'{r.get("id")}: {p}' for r in rows for p in row_problems(r, root)]
    return out + [f'no row covers {t}' for t in sorted(TOPICS - {c for r in rows for c in r.get('covers', [])})]


if __name__ == '__main__':
    data = json.loads((HERE / 'parity.json').read_text('utf-8'))
    bad = problems(data)
    print('\n'.join(bad) or f'{len(data["rows"])} rows are complete')
    for side in ('mac', 'windows'):
        print(f'{side:8}', ', '.join(f'{n} {k}' for k, n in sorted(collections.Counter(r[side]['result'] for r in data['rows']).items())))
    sys.exit(bool(bad))
