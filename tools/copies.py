"""The files that run here byte for byte as in the Mac app and belong to the built-in engine. tests/copies.json has the SHA-256 of each and the commit it comes from.

    python tools/copies.py take <Mac repository> [commit] [more files]     takes all of them anew from that commit, or from the last one there
    python tools/copies.py check                                           every one is there and unchanged

A new file is named as it is to lie here: service/x.py, or page/x.js for a part of the page. What lies in service/ or page/ lies in the main folder of the Mac app, and page/engine/ in its folder engine/. service/ runs in the service; what is different on Windows is
put in when they are loaded (service/macparts.py). page/ holds the parts of the page that are newer than upstream/, see tools/page.py; so that they take nothing back, each has to
be a later version of the one in upstream/, and after every new import of upstream/ they are taken anew. The other repository is only read (git archive), and git changes no end of a line, as it would on Windows."""
import hashlib, io, json, pathlib, re, subprocess, sys, tarfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sha = lambda data: hashlib.sha256(data).hexdigest()
there = lambda n: n[n.index('/') + 1:]   # where it lies in the Mac app
place = lambda root: root / 'tests' / 'copies.json'


def problems(root=ROOT):
    said = json.loads(place(root).read_text('utf-8'))
    return [f'{"changed" if (root / n).is_file() else "missing"}: {n}' for n, want in [*said['engine']['files'].items(), *(('service/' + n, s) for n, s in said['before'].items())] if not (root / n).is_file() or sha((root / n).read_bytes()) != want]


def take(source, commit='HEAD', more=(), root=ROOT):
    """Reads everything first, so a file that is missing there leaves this folder as it was. Returns what is new."""
    said = json.loads(place(root).read_text('utf-8')); old = said['engine']['files']; names = sorted({*old, *more})
    if bad := [n for n in names if not re.fullmatch(r'(service|page|page/engine)/[A-Za-z0-9_]+\.\w+', n)]: raise SystemExit(f'Not a place for a copy: {bad}')
    commit = subprocess.run(['git', '-C', source, 'rev-parse', '--verify', commit + '^{commit}'], check=True, capture_output=True, text=True).stdout.strip()
    on = json.loads((root / 'UPSTREAM.json').read_text('utf-8'))['commit']
    for n in names:
        if n.startswith('page/') and (was := root / 'upstream' / n[5:]).is_file():
            was = was.read_bytes(); mark = hashlib.sha1(b'blob %d\0' % len(was) + was).hexdigest()   # as git names it
            if mark not in subprocess.run(['git', '-C', source, 'rev-list', '--objects', commit, '--', n[5:]], check=True, capture_output=True, text=True).stdout: raise SystemExit(f'{n[5:]} of upstream/ is not among the earlier versions of that commit, so its page would take something back.')
    raw = subprocess.run(['git', '-C', source, '-c', 'core.autocrlf=false', 'archive', '--format=tar', commit, '--', *sorted({there(n) for n in names})], check=True, capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar: data = {m.name: tar.extractfile(m).read() for m in tar if m.isfile()}
    for n in names: (root / n).parent.mkdir(parents=True, exist_ok=True); (root / n).write_bytes(data[there(n)])
    said['engine'] = dict(commit=commit, upstream=on, files={n: sha(data[there(n)]) for n in names})
    said['before'] = {n: s for n, s in said['before'].items() if 'service/' + n not in names}
    place(root).write_bytes((json.dumps(said, indent=1) + '\n').encode())
    return [n for n in names if said['engine']['files'][n] != old.get(n)]


if __name__ == '__main__':
    if sys.argv[1:] == ['check']: bad = problems(); print('\n'.join(bad) or 'the copies are what tests/copies.json says'); sys.exit(bool(bad))
    if len(sys.argv) < 3 or sys.argv[1] != 'take': raise SystemExit(__doc__)
    commit, more = (sys.argv[3], sys.argv[4:]) if len(sys.argv) > 3 and '/' not in sys.argv[3] else ('HEAD', sys.argv[3:])
    print('\n'.join(take(sys.argv[2], commit, more)) or 'nothing changed')
