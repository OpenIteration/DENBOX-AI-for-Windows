"""The list of files, the search for traces of this machine, and the ZIP of package.ps1; and the comparison of an unpacked or installed app with its list.
    python tools/package.py zip <app folder> <new zip> <word that may not be in it>...
    python tools/package.py verify <folder>"""
import hashlib, pathlib, sys, zipfile

SUMS, TOP = 'SHA256SUMS.txt', 'DENBOX AI'
OTHERS = ('unins000.exe', 'unins000.dat', 'unins000.msg')   # the uninstaller writes itself beside the app


def files(app): return {p.relative_to(app).as_posix(): p for p in sorted(app.rglob('*')) if not p.is_dir()}
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()


def traces(app, words):
    """Names of the machine and folders of the build in a file of ours. The files of Python come from its archive unchanged."""
    out = []
    for name, p in files(app).items():
        if name.startswith('runtime/'): continue
        raw = p.read_bytes().lower()
        for w in {f for w in words for f in (w.lower(), w.lower().replace('\\', '/'), w.lower().replace('\\', '\\\\'))}:
            if any(w.encode(code) in raw for code in ('utf-8', 'utf-16-le')): out.append(f'{name} names {w}')
    return out


def verify(folder):
    """What is not as the list says: changed, missing and unknown files."""
    there = {n: p for n, p in files(folder).items() if n not in (SUMS, *OTHERS)}
    listed = {n: h for h, n in (l.split('  ', 1) for l in (folder / SUMS).read_text('utf-8').splitlines())}
    return [f'missing: {n}' for n in listed if n not in there] + [f'not on the list: {n}' for n in there if n not in listed] + [f'changed: {n}' for n in there if n in listed and digest(there[n]) != listed[n]]


def pack(app, out):
    """The same files give the same ZIP."""
    (app / SUMS).unlink(missing_ok=True)
    (app / SUMS).write_bytes(''.join(f'{digest(p)}  {n}\n' for n, p in files(app).items()).encode())
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for n, p in files(app).items():
            i = zipfile.ZipInfo(f'{TOP}/{n}'); i.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(i, p.read_bytes())


if __name__ == '__main__':
    app = pathlib.Path(sys.argv[2])
    if sys.argv[1] == 'zip':
        bad = traces(app, sys.argv[4:])
        if not bad: pack(app, sys.argv[3])
    else: bad = verify(app)
    print('\n'.join(bad) or f'{len(files(app))} files, all as they should be')
    sys.exit(bool(bad))
