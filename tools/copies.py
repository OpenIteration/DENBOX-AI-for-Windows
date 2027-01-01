"""The files that run here byte for byte as in the Mac app and belong to the built-in engine. tests/copies.json has the SHA-256 of each and the commit it comes from.

    python tools/copies.py take <Mac repository> [commit] [more files]     takes all of them anew from that commit, or from the last one there
    python tools/copies.py replies <Mac repository> <commit>               takes service/replies.py, which decides about every answer (docs/REPLIES.md), and service/said.py, which knows a circle: they have a commit of their own until all are in one
    python tools/copies.py check                                           every one is there and unchanged

A new file is named as it is to lie here: service/x.py, or page/x.js for a part of the page. What lies in service/ or page/ lies in the main folder of the Mac app, and page/engine/ in its folder engine/. service/ runs in the service; what is different on Windows is
put in when they are loaded (service/macparts.py). page/ holds the parts of the page that are newer than upstream/, see tools/page.py; so that they take nothing back, each has to
be a later version of the one in upstream/, and after every new import of upstream/ they are taken anew.
The version of the Mac app that upstream/ has (UPSTREAM.json) can be on another line than that commit, so that each has something the other lacks. Then both are joined from the last version that they have in common, by git and by nobody
else, and `joined` in tests/copies.json says so. Where they contradict each other, nothing is taken. Once the Mac app has joined the two lines itself, its file is taken as it is. The other repository is only read (git archive), and git changes no end of a line, as it would on Windows."""
import hashlib, io, json, pathlib, re, subprocess, sys, tarfile, tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sha = lambda data: hashlib.sha256(data).hexdigest()
there = lambda n: n[n.index('/') + 1:]   # where it lies in the Mac app
place = lambda root: root / 'tests' / 'copies.json'


def problems(root=ROOT):
    said = json.loads(place(root).read_text('utf-8'))
    return [f'{"changed" if (root / n).is_file() else "missing"}: {n}' for n, want in [*said['engine']['files'].items(), *said.get('replies', {}).get('files', {}).items(), *(('service/' + n, s) for n, s in said['before'].items())] if not (root / n).is_file() or sha((root / n).read_bytes()) != want]


def git(source, *a): return subprocess.run(['git', '-C', source, *a], check=True, capture_output=True).stdout


def versions(source, commit, name):
    """The versions of a file up to this commit, as git names them, the newest first."""
    return [l.split()[0] for l in git(source, 'rev-list', '--objects', '--topo-order', commit, '--', name).decode().splitlines() if l.endswith(' ' + name)]


def joined(source, name, ours, on, commit):
    """None when the version that upstream/ has is among the earlier ones of this commit, or is not there. Else (both joined, the version that both come from)."""
    theirs, known = versions(source, on, name), {*versions(source, commit, name)}
    if not theirs or theirs[0] in known: return None
    base = next((v for v in theirs if v in known), None)
    if not base: raise SystemExit(f'{name}: the version of upstream/ and that commit have nothing in common.')
    with tempfile.TemporaryDirectory() as t:
        at = [pathlib.Path(t) / n for n in ('ours', 'base', 'theirs')]
        for p, data in zip(at, (ours, git(source, 'cat-file', 'blob', base), git(source, 'cat-file', 'blob', theirs[0]))): p.write_bytes(data)
        got = subprocess.run(['git', 'merge-file', '-p', '--diff3', *map(str, at)], capture_output=True)
        if got.returncode and any(m[1] for m in re.finditer(rb'(?ms)^\|{7}[^\n]*\n(.*?)^={7}$', got.stdout)): raise SystemExit(f'{name}: the version of upstream/ and that commit contradict each other, so nothing was taken.')
        if got.returncode: got = subprocess.run(['git', 'merge-file', '-p', '--union', *map(str, at)], capture_output=True)   # both only added something at the same place
        if got.returncode or not got.stdout: raise SystemExit(f'{name} could not be joined.')
    return got.stdout, base


def take(source, commit='HEAD', more=(), root=ROOT):
    """Reads everything first, so a file that is missing there leaves this folder as it was. Returns what is new."""
    said = json.loads(place(root).read_text('utf-8')); old = said['engine']['files']; names = sorted({*old, *more})
    if bad := [n for n in names if not re.fullmatch(r'(service|page|page/engine)/[A-Za-z0-9_]+\.\w+', n)]: raise SystemExit(f'Not a place for a copy: {bad}')
    commit = subprocess.run(['git', '-C', source, 'rev-parse', '--verify', commit + '^{commit}'], check=True, capture_output=True, text=True).stdout.strip()
    on = json.loads((root / 'UPSTREAM.json').read_text('utf-8'))['commit']
    raw = subprocess.run(['git', '-C', source, '-c', 'core.autocrlf=false', 'archive', '--format=tar', commit, '--', *sorted({there(n) for n in names})], check=True, capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar: data = {m.name: tar.extractfile(m).read() for m in tar if m.isfile()}
    both = {n: v for n in names if (v := joined(source, there(n), data[there(n)], on, commit))}; data.update({there(n): v[0] for n, v in both.items()})
    for n in names: (root / n).parent.mkdir(parents=True, exist_ok=True); (root / n).write_bytes(data[there(n)])
    said['engine'] = dict(commit=commit, upstream=on, files={n: sha(data[there(n)]) for n in names}, **(dict(joined={n: v[1] for n, v in both.items()}) if both else {}))
    said['before'] = {n: s for n, s in said['before'].items() if 'service/' + n not in names}
    place(root).write_bytes((json.dumps(said, indent=1) + '\n').encode())
    return [n for n in names if said['engine']['files'][n] != old.get(n)]


def replies(source, commit, root=ROOT):
    """published stays false here: whoever pushes the commit of the Mac app says so by hand, after it is there for everybody."""
    said, names = json.loads(place(root).read_text('utf-8')), ('replies.py', 'said.py')
    commit = subprocess.run(['git', '-C', source, 'rev-parse', '--verify', commit + '^{commit}'], check=True, capture_output=True, text=True).stdout.strip()
    data = {'service/' + n: subprocess.run(['git', '-C', source, 'cat-file', 'blob', f'{commit}:{n}'], check=True, capture_output=True).stdout for n in names}   # the bytes themselves, with no change of line ends
    for n, raw in data.items(): (root / n).write_bytes(raw)
    said['replies'] = dict(commit=commit, published=False, files={n: sha(raw) for n, raw in data.items()}); said['before'] = {n: s for n, s in said['before'].items() if n not in names}; place(root).write_bytes((json.dumps(said, indent=1) + '\n').encode()); return commit


if __name__ == '__main__':
    if sys.argv[1:2] == ['replies'] and len(sys.argv) == 4: print(replies(*sys.argv[2:])); sys.exit()
    if sys.argv[1:] == ['check']: bad = problems(); print('\n'.join(bad) or 'the copies are what tests/copies.json says'); sys.exit(bool(bad))
    if len(sys.argv) < 3 or sys.argv[1] != 'take': raise SystemExit(__doc__)
    commit, more = (sys.argv[3], sys.argv[4:]) if len(sys.argv) > 3 and '/' not in sys.argv[3] else ('HEAD', sys.argv[3:])
    print('\n'.join(take(sys.argv[2], commit, more)) or 'nothing changed')
