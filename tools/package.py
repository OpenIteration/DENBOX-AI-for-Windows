"""The list of files, the search for traces of this machine, and the ZIP of package.ps1; and the comparison of an unpacked or installed app with its list.
    python tools/package.py zip <app folder> <new zip> <word that may not be in it>...
    python tools/package.py verify <folder>
    python tools/package.py cut <file> <bytes>       makes pieces of it, <file>.001 and so on, in its place; put one after the other they are the same file
Files can have gigabytes, so all are read in pieces."""
import hashlib, pathlib, shutil, sys, zipfile

SUMS, TOP = 'SHA256SUMS.txt', 'DENBOX AI'
PIECE = 4 << 20   # bytes read at a time
STORED = '.gguf',   # weights do not get smaller, and packing them would take an hour
OTHERS = ('unins000.exe', 'unins000.dat', 'unins000.msg')   # the uninstaller writes itself beside the app


def files(app): return {p.relative_to(app).as_posix(): p for p in sorted(app.rglob('*')) if not p.is_dir()}
def digest(p):
    with open(p, 'rb') as f: return hashlib.file_digest(f, 'sha256').hexdigest()


def pieces(p, over):
    """Its bytes in small letters, a piece at a time. Each begins with the last `over` bytes of the one before, so that nothing across an edge is missed."""
    last = b''
    with open(p, 'rb') as f:
        while part := f.read(PIECE):
            part = last + part.lower(); yield part
            last = part[-over:] if over else b''


def traces(app, words):
    """Names of the machine and folders of the build in a file of ours. The files of Python come from its archive unchanged."""
    out, words = [], sorted({f for w in words for f in (w.lower(), w.lower().replace('\\', '/'), w.lower().replace('\\', '\\\\'))}); asked = [(w, w.encode(code)) for w in words for code in ('utf-8', 'utf-16-le')]
    over = max((len(raw) for _, raw in asked), default=1) - 1
    for name, p in files(app).items():
        if name.startswith('runtime/'): continue
        found = {w for part in pieces(p, over) for w, raw in asked if raw in part}
        out += [f'{name} names {w}' for w in words if w in found]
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
            i = zipfile.ZipInfo(f'{TOP}/{n}'); i.compress_type = zipfile.ZIP_STORED if n.endswith(STORED) else zipfile.ZIP_DEFLATED; i.file_size = p.stat().st_size   # known before, so that a large one gets the form for large ones (ZIP64)
            with open(p, 'rb') as f, z.open(i, 'w') as to: shutil.copyfileobj(f, to, PIECE)


def cut(p, size):
    """For a place that takes no file of this size."""
    out = []
    with open(p, 'rb') as f:
        while part := f.read(min(PIECE, size)):
            out.append(p.with_name(f'{p.name}.{len(out) + 1:03}')); left = size
            with open(out[-1], 'wb') as to:
                while part:
                    to.write(part); left -= len(part); part = f.read(min(PIECE, left)) if left else b''
    p.unlink(); return out


if __name__ == '__main__':
    app = pathlib.Path(sys.argv[2])
    if sys.argv[1] == 'cut': print('\n'.join(p.name for p in cut(app, int(sys.argv[3])))); sys.exit()
    if sys.argv[1] == 'zip':
        bad = traces(app, sys.argv[4:])
        if not bad: pack(app, sys.argv[3])
    else: bad = verify(app)
    print('\n'.join(bad) or f'{len(files(app))} files, all as they should be')
    sys.exit(bool(bad))
