"""Writes docs/PARITY-AUDIT.md from parity.json, so that the audit cannot say more than the table.   python -X utf8 parity/audit.py"""
import json, pathlib, re

HERE = pathlib.Path(__file__).resolve().parent
AUDIT = HERE.parent / 'docs' / 'PARITY-AUDIT.md'
# The heading and the first line of each part, in the order of the audit. A result that no row has is named in the counts only.
PARTS = dict(verified=('Verified on Windows', 'The shared fixture passed on Windows and nothing is open.'),
             implemented=('Complete in code, not checked against the shared fixture', ''),
             partial=('Partly checked on Windows', 'A run on Windows saw part of the feature. What is under "Open" was not seen there.'),
             untested=('There, and unproven on Windows', 'The code is in the app. No run on Windows has used it.'),
             unbuilt=('Not built for Windows', 'There is nothing to try.'),
             blocked=('Waiting for something outside this project', ''), unavailable=('Does not exist on Windows', ''))
RUN = re.compile(r'\b5\d{10}\b')


def render(data):
    rows = data['rows']
    of = {k: [r for r in rows if r['windows']['result'] == k] for k in PARTS}
    out = ['# Parity audit: DENBOX AI for Windows against the Mac app', '',
           f'Made from [parity.json](../parity/parity.json) by `parity/audit.py`, table of {data["updated"]}. Do not change this file by hand.', '',
           '## What this rests on', '']
    out += [f'- Run {n}: {what}.' for n, what in data['windows_runs'].items()]
    out += ['',
            '**No run has used the shared files of the Mac app 0.19.0 yet**, which are the ones here now. With those of 0.18.0, run 51728228662 (the main checks) and run 51724996821 (the window) passed. A row that names an older run was not tried again by hand with them.', '',
            'A pass is a pass of the commit that its run names; a row that names an older run was not read again. All runs were on rented Windows Server 2025 machines without',
            'a graphics card. Never done: a PC that people use, Windows 11 or 10 itself, a screen reader, a real cloud account, the real Ollama, LM Studio or PerfLimiter, a',
            'download of a model over a home or a metered connection, a signed build.', '',
            '## Counts', '', f'{len(rows)} rows.', '', '| Result for Windows | Rows |', '|---|---|']
    out += [f'| {k} | {len(of[k])} |' for k in data['results']]
    for kind, (title, about) in PARTS.items():
        if not of[kind]: continue
        out += ['', f'## {title} ({len(of[kind])})', '']
        if about: out += [about, '']
        for r in of[kind]:
            seen = sorted(set(RUN.findall(r['windows']['evidence'] or '')))
            gap = r['gaps'].split(' Mac:')[0].removeprefix('Windows: ').removeprefix('not built. ').removeprefix('not built: ').removeprefix('unproven on Windows. ')
            if re.match(r'[a-z]+[ ,]', gap) and not gap.startswith('macOS '): gap = gap[0].upper() + gap[1:]
            if gap == 'Windows: not built.' or gap == 'not built.': gap = ''
            out.append(f'- **{r["id"]} {r["feature"]}**' + (f' (run {", ".join(seen)})' if seen else '') + ('. ' + gap if kind != 'partial' and gap else ''))
            if kind == 'partial': out.append(f'  Open: {gap}')
    return '\n'.join(out) + '\n'


if __name__ == '__main__':
    AUDIT.write_text(render(json.loads((HERE / 'parity.json').read_text('utf-8'))), 'utf-8', newline='\n')
    print(AUDIT)
