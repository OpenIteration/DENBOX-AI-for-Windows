"""The files this project takes from the Mac app, unchanged. UPSTREAM.json names the commit and the SHA-256 of each file.

    python tools/upstream.py check                          every file is there, unchanged, and there is no other
    python tools/upstream.py import <Mac repository> <commit> [more files]     takes the same files from that commit

The import only reads the other repository (git archive), and prints what changed. Look at that before you commit it."""
import hashlib, io, json, pathlib, re, subprocess, sys, tarfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGE = 'built.html'   # the page the Mac app shows. It is built here from the same parts, and must come out the same
sha = lambda data: hashlib.sha256(data).hexdigest()


def problems(root=ROOT):
    named = json.loads((root / 'UPSTREAM.json').read_text('utf-8'))['files']
    there = {p.relative_to(root / 'upstream').as_posix(): p for p in (root / 'upstream').rglob('*') if not p.is_dir()}
    return ([f'missing: {n}' for n in named if n not in there] + [f'not in UPSTREAM.json: {n}' for n in sorted(there) if n not in named]
            + [f'changed: {n}' for n, p in sorted(there.items()) if n in named and (p.is_symlink() or sha(p.read_bytes()) != named[n])])


def take(source, commit, more=(), root=ROOT):
    """Reads everything first, so a file that is missing there leaves this folder as it was."""
    if not re.fullmatch('[0-9a-f]{40}', commit): raise SystemExit('Give the whole commit id, 40 characters.')
    if bad := problems(root) if (root / 'upstream').exists() else []: raise SystemExit('\n'.join(['Not imported, the folder is not in order:', *bad]))
    record = json.loads((root / 'UPSTREAM.json').read_text('utf-8'))
    old = record.get('files', {})
    names = sorted({*old, *more})
    raw = subprocess.run(['git', '-C', source, 'archive', '--format=tar', commit, '--', PAGE, *names], check=True, capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar: data = {m.name: tar.extractfile(m).read() for m in tar if m.isfile()}
    page = data.pop(PAGE, b'')
    if data.keys() != set(names): raise SystemExit(f'Not plain files in that commit: {sorted(set(names) ^ data.keys())}')
    for name in names:
        path = root / 'upstream' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data[name])
    record.update(commit=commit, page_sha256=sha(page), files={n: sha(data[n]) for n in names})
    (root / 'UPSTREAM.json').write_bytes((json.dumps(record, indent=1) + '\n').encode())
    return [n for n in names if record['files'][n] != old.get(n)]


if __name__ == '__main__':
    if sys.argv[1:] == ['check']:
        bad = problems()
        print('\n'.join(bad) or 'upstream/ is exactly what UPSTREAM.json says')
        sys.exit(bool(bad))
    if len(sys.argv) < 4 or sys.argv[1] != 'import': raise SystemExit(__doc__)
    print('\n'.join(take(sys.argv[2], sys.argv[3], sys.argv[4:])) or 'nothing changed')
