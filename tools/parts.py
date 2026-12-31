"""Checks a finished app folder against parts.json, writes its NOTICES.txt, and lists the SHA-256 of every file.
    python tools/parts.py <app folder> <new list> [release | publish]     with the Python of the app; `release` and `publish` also ask whether each file may be given out"""
import fnmatch, json, pathlib, re, runpy, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
ALL = json.loads((ROOT / 'parts.json').read_text('utf-8'))
PARTS, MICROSOFT = ALL['parts'], ALL['microsoft']
MAY = set((ROOT / 'licences/files.txt').read_text('utf-8').splitlines())   # every file of others, looked at one by one. What is new is looked at first, for where it comes from, then added
B = runpy.run_path(str(ROOT / 'tools/builtin.py'))
BUILT = json.loads((ROOT / 'engines/built.json').read_text('utf-8'))


def owner(name): return next((p['name'] for p in PARTS if any(fnmatch.fnmatchcase(name, s) for s in p['ships'])), None)


def notice(part): return f'licences/notice-{part["name"].lower()}.txt'   # what its package brings about others, if build.ps1 found it to be more than the texts that are there


def own(app):
    """The files that the manifest of the built-in engine names, and their licence texts."""
    try: m = B['E']['read']((app / 'builtin' / B['E']['NAME']).read_bytes())
    except (OSError, ValueError): return ()
    return {B['E']['NAME'], *(f['file'] for f in B['E']['files'](m)), *(x['licence']['file'] for x in B['models'](m))}


def listed(name, app=None):
    """Whether this file may be in the app: our own is in this repository, that of others is on a list."""
    if name.startswith('builtin/'): return not app or name[8:] in own(app)
    if name.startswith('engine/'): return name[7:] in BUILT['files'] and name[7:] not in BUILT['left_out']
    if name.startswith(('service/', 'licences/')) and (ROOT / name).is_file(): return True
    return name in MAY or name.startswith('licences/') and any(name in (*p['texts'], notice(p)) for p in PARTS)


def replaced(app):
    """Whether the piece of pypdf that comes from elsewhere is our own version."""
    ours = runpy.run_path(str(ROOT / 'tools/replaced.py'))
    file = app / ours['FILE']
    if not file.is_file(): return True   # then pypdf as a whole is missing, and that is said below
    text = file.read_bytes().decode()
    try: return ours['with_ours'](text) == text
    except (ValueError, SyntaxError): return False


def problems(app, release=False):
    files = sorted(p.relative_to(app).as_posix() for p in app.rglob('*') if not p.is_dir())
    out = [f'belongs to no part: {n}' for n in files if not owner(n)]
    out += [f'not in licences/files.txt, the files that may be in the app: {n}' for n in files if owner(n) and not listed(n, app)]
    out += [f'{p["name"]} {p["version"]}: its files were read in version {p["read"]}. Look at what is new, then change `read`' for p in PARTS if p.get('read', p.get('version')) != p.get('version')]
    if not replaced(app): out.append('pypdf: the piece in tools/replaced.py is not our own version')
    for p in PARTS:
        if any(p.get(k) and not any(n.startswith(k + '/') for n in files) for k in ('engine', 'builtin')) or p.get('release') and not release: continue
        if p['ships'] and not any(owner(n) == p['name'] for n in files): out.append(f'{p["name"]}: nothing of it is there')
        missing = [t for t in p['texts'] if not (app / t).is_file()]
        out += [f'{p["name"]}: licence text {t} is missing' for t in missing]
        if p['texts'] and not missing:
            text = '\n'.join((app / t).read_text('utf-8', 'replace') for t in p['texts'])
            out += [f'{p["name"]}: its licence text does not say {w!r}' for w in p.get('names', []) if w not in text]
    return out


def withheld(app):
    """What keeps this app from being packed for others."""
    out = [] if (app / 'engine').is_dir() else ['there is no model engine in it']
    if not (app / 'builtin').is_dir(): out.append('the built-in engine is not in it')
    else:
        out += B['wrong'](app / 'builtin')
        if not out and (m := B['E']['look'](app / 'builtin')['manifest']) and not (m['edition'] and all(m['items'].values())): out.append('the built-in engine has no edition, or its instructions or its book of abilities are not there')
    out += [] if (app / 'TERMS.txt').is_file() else ["TERMS.txt is missing: the terms for the Microsoft code inside Python's programs"]
    names = sorted(p.relative_to(app).as_posix() for p in app.rglob('*') if any(fnmatch.fnmatchcase(p.name.lower(), s) for s in MICROSOFT['files']))
    linked = BUILT.get('runtime') != 'none'   # only an engine whose list says that it has none may pass
    if linked and (app / 'engine').is_dir(): names.append("the model engine, which has code of Microsoft's C++ runtime inside")
    return out + [f'may not be given out, see "microsoft" in parts.json: {n}' for n in names]


def versions():
    """What the parts inside this Python say about themselves. libffi and liblzma do not tell; theirs are from the publisher's list."""
    import _decimal, platform, pyexpat, sqlite3, ssl, zlib
    said = {'OpenSSL': ssl.OPENSSL_VERSION.split()[1], 'SQLite': sqlite3.sqlite_version, 'zlib, HACL* and BLAKE2': zlib.ZLIB_RUNTIME_VERSION,
            'Expat': pyexpat.EXPAT_VERSION.removeprefix('expat_'), 'libmpdec': _decimal.__libmpdec_version__, 'Python': platform.python_version()}
    listed = {p['name'].removesuffix(', in Python'): p.get('version', '') for p in PARTS}
    return [f'{n}: parts.json says {listed[n]}, the file says {v}' for n, v in said.items() if re.split('[+,]', listed[n])[0] != v]


def notices(app):
    rows = [f'{p["name"]} {p.get("version", "")}'.strip() + f'\n    Licence: {p["licence"]}\n    Text: {", ".join([*p["texts"], *[notice(p)] * (app / notice(p)).is_file()]) or "none needed"}\n' for p in PARTS if p['ships'] and not p.get('builtin') and (not p.get('engine') or (app / 'engine').is_dir()) and (not p.get('release') or (app / p['texts'][0]).is_file())]
    return 'What is in this copy of DENBOX AI, and under which licence. The texts are in the files named here.\n\n' + '\n'.join(rows + (B['notices'](app / 'builtin') if (app / 'builtin' / B['E']['NAME']).is_file() else []))


if __name__ == '__main__':
    app = pathlib.Path(sys.argv[1])
    text, file = notices(app).encode(), app / 'NOTICES.txt'
    if not file.is_file() or file.read_bytes() != text: file.write_bytes(text)   # a second look changes nothing
    lines = [f'{B['E']['digest'](p)}  {n}\n' for n, p in sorted((p.relative_to(app).as_posix(), p) for p in app.rglob('*') if not p.is_dir())]
    pathlib.Path(sys.argv[2]).write_bytes(''.join(lines).encode())
    release = sys.argv[3:] in (['release'], ['publish'])
    bad = problems(app, release) + versions() + (withheld(app) if release else [])
    print('\n'.join(bad) or f'{len(lines)} files, each from a known part with its licence')
    sys.exit(bool(bad))
