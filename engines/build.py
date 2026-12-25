"""The parts of engines/build.ps1 that are not about Windows users: checks the source, builds it, checks what came out.
    build.py source <work>            checks the archive against its git tree and unpacks it
    build.py make <work>              builds in <work>/out and gathers the files in <work>/made
    build.py check <folder> <list>    checks the finished files and writes the list of their hashes
    build.py verify <folder> <list>   the files are still the ones on the list
What to build and what to expect is in build.json."""
import fnmatch, hashlib, json, pathlib, shutil, struct, subprocess, sys, tarfile

PLAN = json.loads(pathlib.Path(__file__).with_name('build.json').read_text('utf-8'))


def tree(archive):
    """The git tree of an archive from GitHub. Read from the archive itself, because Windows keeps no executable marks when it unpacks."""
    root = {}
    with tarfile.open(archive) as tar:
        for m in tar:
            names = m.name.split('/')[1:]   # without the outer folder
            if m.isdir() or not names: continue
            if not (m.isfile() or m.issym()): sys.exit(f'Not a plain file: {m.name}')
            data = m.linkname.encode() if m.issym() else tar.extractfile(m).read()
            at = root
            for n in names[:-1]: at = at.setdefault(n, {})
            at[names[-1]] = (b'120000' if m.issym() else b'100755' if m.mode & 0o100 else b'100644', hashlib.sha1(b'blob %d\0' % len(data) + data).digest())

    def total(folder):
        rows = [(n.encode(), b'40000', total(v)) if isinstance(v, dict) else (n.encode(), *v) for n, v in folder.items()]
        rows.sort(key=lambda r: r[0] + b'/' * (r[1] == b'40000'))   # git's own order
        body = b''.join(mode + b' ' + n + b'\0' + h for n, mode, h in rows)
        return hashlib.sha1(b'tree %d\0' % len(body) + body).digest()
    return total(root).hex()


def source(work):
    archive = work / 'llama.cpp.tar.gz'
    got = tree(archive)
    if got != PLAN['tree']: sys.exit(f'The source is not the expected one: its git tree is {got}')
    with tarfile.open(archive) as tar: tar.extractall(work / 'unpacked', filter='data')
    next((work / 'unpacked').iterdir()).rename(work / 'source')
    print(f'  ok    the source has the git tree {got}')


def make(work):
    """The same folder for every build, so its name cannot make two builds differ. The libraries of llvm-mingw that the engine needs beside it are copied from llvm-mingw."""
    out, made, llvm = work / 'out', work / 'made', work / 'llvm'
    for old in (out, made):
        if old.exists(): shutil.rmtree(old)
    compiler = llvm / 'bin/x86_64-w64-mingw32-clang.exe'
    target = subprocess.run([str(compiler), '-dumpmachine'], capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip()
    if target != 'x86_64-w64-windows-gnu': sys.exit(f'The compiler does not build for MinGW: {target!r}')
    options = [f'-D{o}' for group in PLAN['options'].values() for o in group]
    options.append(f"-DCMAKE_PROJECT_INCLUDE={pathlib.Path(__file__).with_name('build.cmake').resolve().as_posix()}")
    with open(work / 'log.txt', 'wb') as log:
        for step in (['-S', str(work / 'source'), '-B', str(out), '-G', 'Ninja', *options], ['--build', str(out), '--target', 'llama-server']):
            if subprocess.run(['cmake', *step], stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL).returncode: sys.exit('llama.cpp could not be built')
    said = ' '.join((work / 'log.txt').read_text('utf-8', 'replace').split())   # CMake breaks its lines
    for want in ('compiler identification is Clang 22.1.8', 'Found OpenMP: TRUE', 'building without an embedded UI'):
        if want not in said: sys.exit(f'The build did not say: {want}')
    made.mkdir()
    for name in PLAN['files']:
        at = llvm / 'x86_64-w64-mingw32/bin' / name if name in PLAN['from llvm-mingw'] else work / 'source/LICENSE' if name == 'LICENSE' else work / name if name.startswith('LICENSE-') else out / 'bin' / name
        if not at.is_file(): sys.exit(f'The build made no {name}; it made: {sorted(p.name for p in (out / "bin").iterdir())}')
        shutil.copyfile(at, made / name)
    extra = sorted(p.name for p in (out / 'bin').iterdir() if p.suffix in ('.dll', '.exe') and p.name not in PLAN['files'])
    if extra: sys.exit(f'The build made programs nobody expected: {extra}')


def imports(file):
    """The libraries a Windows program needs, also those it loads only when they are used."""
    b = file.read_bytes()
    pe = struct.unpack_from('<I', b, 60)[0]
    if b[:2] != b'MZ' or b[pe:pe + 4] != b'PE\0\0' or struct.unpack_from('<H', b, pe + 4)[0] != 0x8664 or struct.unpack_from('<H', b, pe + 24)[0] != 0x20b: raise ValueError('not a program for x64')
    sections, extra = struct.unpack_from('<H', b, pe + 6)[0], struct.unpack_from('<H', b, pe + 20)[0]
    table = [struct.unpack_from('<IIII', b, pe + 24 + extra + 40 * n + 8) for n in range(sections)]
    def at(address): return next(address - start + where for size, start, raw, where in table if start <= address < start + max(size, raw))
    def text(address): p = at(address); return b[p:b.index(b'\0', p)].decode('ascii').lower()
    names = set()
    for entry, size, name in ((1, 20, 12), (13, 32, 4)):   # the import table, and the one for later loading
        address = struct.unpack_from('<I', b, pe + 24 + 112 + 8 * entry)[0]
        if not address: continue
        p = at(address)
        while (to := struct.unpack_from('<I', b, p + name)[0]): names.add(text(to)); p += size
    return sorted(names)


def hashes(folder): return {p.name: [p.stat().st_size, hashlib.sha256(p.read_bytes()).hexdigest()] for p in sorted(folder.iterdir())}


def check(folder, to):
    """Every expected file and no other, nothing of the web page or of TLS in them, and every library they need is known."""
    bad = []
    there = {p.name for p in folder.iterdir()}
    if there != set(PLAN['files']): bad.append(f"missing or not expected: {sorted(there ^ set(PLAN['files']))}")
    beside = {n.lower() for n in there}
    fits = lambda name, kind: any(fnmatch.fnmatchcase(name, p) for p in PLAN[kind])
    for p in sorted(folder.iterdir()):
        if p.suffix not in ('.dll', '.exe'): continue
        b = p.read_bytes()
        bad += [f'{p.name} contains {w}' for w in PLAN['never inside'] if w.encode() in b]
        try: needs = imports(p)
        except (ValueError, StopIteration, struct.error) as e: bad.append(f'{p.name}: {e or "cannot be read"}'); continue
        print(f'  info  {p.name} imports {", ".join(needs) or "nothing"}')
        for n in needs:
            if fits(n, 'never needed'): bad.append(f'{p.name} needs {n} from Microsoft, which not every Windows has')
            elif n not in beside and not fits(n, 'part of Windows'): bad.append(f'{p.name} needs {n}, which is neither beside it nor known as a part of Windows')
    for b in bad: print(f'  FAIL  {b}')
    if bad: sys.exit(1)
    to.write_text(json.dumps(dict(version=PLAN['version'], build=PLAN['build'], commit=PLAN['commit'], runtime='none', files=hashes(folder)), indent=1), 'utf-8')
    print(f'  ok    {len(there)} files, {sum(p.stat().st_size for p in folder.iterdir()) // 2 ** 20} MB, without web page and TLS, and none needs a file of Microsoft that is not in Windows')


def verify(folder, to):
    want, got = json.loads(to.read_text('utf-8'))['files'], hashes(folder)
    odd = sorted(n for n in want.keys() | got.keys() if want.get(n) != got.get(n))
    if odd: print(f'  info  not the same: {", ".join(odd)}'); sys.exit(1)
    print(f'  ok    {len(got)} files are the ones on the list')


if __name__ == '__main__':
    {'source': source, 'make': make, 'check': check, 'verify': verify}[sys.argv[1]](*map(pathlib.Path, sys.argv[2:]))
