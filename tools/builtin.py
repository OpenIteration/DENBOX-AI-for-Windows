"""The files of the built-in engine for the app and the installer. All about them stands in engine/manifest.json, in the same form as in the Mac app: another model needs a change there alone.
    python tools/builtin.py get <standard | extended> <folder>                 fetches what is missing from the pinned addresses, checks its size and SHA-256
    python tools/builtin.py put <standard | extended> <folder> <new folder>    puts the files with the finished manifest into the app. No second copy is made where the disk can do without
    python tools/builtin.py lines <folder in the app> <new .iss>               the lines about them for installer/DENBOX.iss
    python tools/builtin.py made-up <new folder> <number>                      a tiny engine that only looks like one, for the check of the installer
    python tools/builtin.py stand-in <folder> <bytes> <manifest>              a file of exactly that size that only looks like a model and cannot be compressed, and the manifest that names it, to try the packaging at its true size
standard: the smaller model. extended: the larger one as well."""
import json, os, pathlib, re, runpy, shutil, sys, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
E = runpy.run_path(str(ROOT / 'service/enginefile.py'))
SPARE = 1 << 30   # bytes that stay free on the disk


def manifest(edition, root=ROOT):
    """The manifest as it goes into an app of this edition, with the words of the engine and its book of abilities as they are now."""
    folder = root / 'engine'; m = E['read']((folder / E['NAME']).read_bytes())
    if edition not in m['editions']: raise SystemExit(f'The edition is standard or extended, not {edition}')
    if m['edition'] or any(m['items'].values()): raise SystemExit('engine/manifest.json is that of a finished app; in the source, edition and items are null')
    items = {n: dict(file=f, bytes=(folder / f).stat().st_size, sha256=E['digest'](folder / f)) if (folder / f).is_file() else None for n, f in E['ITEMS'].items()}
    return E['read'](json.dumps(m | dict(edition=edition, items=items)))


def models(m): return [x for x in m['models'] if x['level'] in E['levels'](m)]
def weights(m): return [f for x in models(m) for f in (x, x['adapter']) if f]
def whole(p, f): return p.is_file() and p.stat().st_size == f['bytes'] and E['digest'](p) == f['sha256']


class Secure(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, url):
        if urllib.parse.urlsplit(url).scheme != 'https': raise OSError('sent to an address without https')
        return super().redirect_request(req, fp, code, msg, headers, url)


def fetch(url, to, size):
    """A cut connection goes on where it stopped. Never more than `size` bytes."""
    have = to.stat().st_size if to.is_file() else 0
    if have >= size: to.unlink(); have = 0   # it is all there, and it was wrong
    r = urllib.request.build_opener(Secure).open(urllib.request.Request(url, headers={'User-Agent': 'build', **({'Range': f'bytes={have}-'} if have else {})}), timeout=60)
    with r, open(to, 'ab' if r.status == 206 else 'wb') as w:
        have = w.tell()
        while part := r.read(E['PIECE']):
            have += len(part)
            if have > size: raise OSError('the file is larger than it may be')
            w.write(part)


def get(edition, folder, root=ROOT, fetch=fetch, tries=6):
    folder.mkdir(parents=True, exist_ok=True); todo = [f for f in weights(manifest(edition, root)) if not whole(folder / f['file'], f)]
    need, free = sum(f['bytes'] for f in todo), shutil.disk_usage(folder).free
    if todo and free < need + SPARE: raise SystemExit(f'The model files need {need / 1e9:.1f} GB and 1 GB in reserve; {free / 1e9:.1f} GB are free')
    for f in todo:
        part, why = folder / (f['file'] + '.part'), ''
        for n in range(tries):
            try: fetch(f['get'][n % len(f['get'])], part, f['bytes'])
            except (OSError, ValueError) as e: why = type(e).__name__; continue   # among them everything of urllib
            if whole(part, f): os.replace(part, folder / f['file']); break
            why = 'it is not the file of the manifest'
        else: raise SystemExit(f'{f["file"]} could not be fetched: {why}')


def link(a, b):
    try: os.link(a, b)
    except OSError: shutil.copyfile(a, b)


def put(edition, folder, to, root=ROOT):
    """[what is wrong]; empty when the engine is in the app."""
    m, out = manifest(edition, root), []; to.mkdir(parents=True)
    built = json.loads((ROOT / 'engines/built.json').read_text('utf-8'))['version']
    if E['_version'](m['least_engine']) > E['_version'](built): return [f'the manifest needs llama.cpp {m["least_engine"]}, the app has {built}']
    for x in models(m):
        for f in (x, x['adapter']):
            if not f: continue
            if not (folder / f['file']).is_file(): out.append(f'{f["file"]} is not there'); continue
            link(folder / f['file'], to / f['file'])
        if (to / x['file']).is_file():
            try: out += [f'{x["file"]}: the file says {v} for {k}, the manifest {x[k]}' for k, v in E['inside'](to / x['file']).items() if v != x[k]]
            except (OSError, ValueError) as e: out.append(f'{x["file"]}: {e}')
    for n in {x['licence']['file'] for x in models(m)} | {f['file'] for f in m['items'].values() if f}:
        if (root / 'engine' / n).is_file(): shutil.copyfile(root / 'engine' / n, to / n)
    (to / E['NAME']).write_text(json.dumps(m, indent=1, ensure_ascii=False) + '\n', 'utf-8', newline='\n')
    return out or wrong(to)


def wrong(folder):
    """What keeps the engine in this app from being whole. Reads every byte."""
    at = E['check'](folder)
    if at['kind'] != 'ok': return ['the built-in engine is not whole: ' + at['kind']]
    out = []
    for x in models(at['manifest']):
        l = x['licence']; f = folder / l['file']
        if not f.is_file() or E['digest'](f) != l['sha256']: out.append(f'the licence text of {x["name"]} is missing or changed')
        elif l['holder'] not in f.read_text('utf-8'): out.append(f'the licence text of {x["name"]} does not name {l["holder"]}')
    return out


def notices(folder):
    """The rows for NOTICES.txt."""
    m = E['read']((folder / E['NAME']).read_bytes()); out = []
    for x in models(m):
        s, l = x['source'], x['licence']
        out.append(f'{x["name"]} {x["quantization"]}, the model of the built-in engine\n    Licence: {l["name"]}, {l["holder"]}\n    Text: {folder.name}/{l["file"]}\n    From: {s["repository"]}/tree/{s["revision"]}\n    Its publisher made it from {x["base"]["repository"]}, revision {x["base"]["revision"]}\n'
                   + (''.join(f'    Changed by DENBOX AI: {c}\n' for c in x['changes']) or f'    Not changed. SHA-256 {x["sha256"]}\n') + (f'    With an adapter made by DENBOX AI, {x["adapter"]["file"]}: {x["adapter"]["made"]}\n' if x['adapter'] else ''))
    return out


def lines(folder):
    """One entry for each large file, so that it is stored as it is, checked while the installer is made, and left alone where the same file is there already."""
    m = E['read']((folder / E['NAME']).read_bytes()); large = weights(m)
    names = [E['NAME'], *(f['file'] for f in E['files'](m)), *sorted({x['licence']['file'] for x in models(m)})]
    bad = [n for n in names if not re.fullmatch(r'[\w.-]+', n)]
    if bad: raise SystemExit('A name that the installer cannot take: ' + ', '.join(bad))
    rest = sum(p.stat().st_size for p in folder.parent.rglob('*') if p.is_file() and p.parent != folder)
    out = ['[Files]', '; Made by tools/builtin.py from the manifest in the app', f'#define Program "{rest}"']   # it comes after a part with code, where a comment of this kind is none
    out += [f'Source: "{{#App}}\\builtin\\{f["file"]}"; DestDir: "{{app}}\\builtin"; Flags: ignoreversion nocompression solidbreak; Hash: "{f["sha256"]}"; Check: Wanted({n})' for n, f in enumerate(large)]
    out += ['[Code]', 'procedure Models();', 'begin'] + [f"  AddModel('{f['file']}', '{f['bytes']}', '{f['sha256']}');" for f in large]
    return '\n'.join(out + [f"  Ours := '|{'|'.join(names)}|';", 'end;', ''])


def stand_in(folder, size, manifest_file):
    """Says about itself what a real file does, and the rest is chance. An app with it can be installed, but its engine cannot think. The manifest is changed in place, so this is for a copy of the source that is thrown away."""
    import hashlib, struct
    text = lambda s: struct.pack('<Q', len(s)) + s.encode(); one = lambda k, v: text(k) + (struct.pack('<I', 8) + text(v) if type(v) is str else struct.pack('<II', 4, v))
    said = [one('general.architecture', 'qwen3'), one('general.file_type', 15), one('qwen3.context_length', 40960), one('tokenizer.chat_template', 'made up'), one('tokenizer.ggml.model', 'gpt2'), one('tokenizer.ggml.pre', 'qwen2'), text('tokenizer.ggml.tokens') + struct.pack('<IIQ', 9, 8, 1) + text('made up')]
    m = json.loads(manifest_file.read_text('utf-8')); x = m['models'][0]; name, sha = 'made-up-4b.gguf', hashlib.sha256(); folder.mkdir(parents=True, exist_ok=True)
    with open(folder / name, 'wb') as f:
        part = b'GGUF' + struct.pack('<IQQ', 3, 0, len(said)) + b''.join(said); left = size - len(part)
        if left < 0: raise SystemExit('A file of this size has no room for what it says about itself')
        while part: f.write(part); sha.update(part); part = os.urandom(min(E['PIECE'], left)); left -= len(part)
    f = dict(bytes=size, sha256=sha.hexdigest()); x.update(f, file=name, name='A made-up model', get=['https://example.org/' + name], changes=[], adapter=None, source=x['source'] | f | dict(file=name), **E['inside'](folder / name))
    m.update(engine='made-up-full-size', models=[x], editions=dict(standard=[x['level']], extended=[x['level']])); manifest_file.write_text(json.dumps(E['read'](json.dumps(m)), indent=1) + '\n', 'utf-8', newline='\n')


def made_up(to, number):
    """The words that a real file begins with, and a few bytes that differ with the number."""
    import hashlib, struct
    text = lambda s: struct.pack('<Q', len(s)) + s.encode(); sha = lambda b: hashlib.sha256(b).hexdigest()
    raw = b'GGUF' + struct.pack('<IQQ', 3, 0, 1) + text('general.architecture') + struct.pack('<I', 8) + text('qwen3') + b'\0' * 64 + b'made up %d ' % int(number) * 4000
    m = manifest('standard'); x = m['models'][0]; f = dict(bytes=len(raw), sha256=sha(raw)); x.update(f, changes=[], adapter=None, source=x['source'] | f); m['engine'] = f'made-up-{int(number)}'
    m['models'], m['editions'], m['items'] = [x], dict(standard=[x['level']], extended=[x['level']]), dict.fromkeys(m['items'])
    to.mkdir(parents=True); (to / x['file']).write_bytes(raw); shutil.copyfile(ROOT / 'engine' / x['licence']['file'], to / x['licence']['file']); (to / E['NAME']).write_text(json.dumps(E['read'](json.dumps(m)), indent=1), 'utf-8')


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) == 3 and a[0] == 'get': get(a[1], pathlib.Path(a[2]))
    elif len(a) == 4 and a[0] == 'put':
        bad = put(a[1], *map(pathlib.Path, a[2:])); print('\n'.join(bad) or f'The built-in engine, {a[1]}: ' + ', '.join(f'{x["name"]} {x["quantization"]}, {x["bytes"]} bytes' for x in models(manifest(a[1])))); sys.exit(bool(bad))
    elif len(a) == 3 and a[0] == 'lines': pathlib.Path(a[2]).write_text(lines(pathlib.Path(a[1])), 'utf-8', newline='\n')
    elif len(a) == 4 and a[0] == 'stand-in': stand_in(pathlib.Path(a[1]), int(a[2]), pathlib.Path(a[3]))
    elif len(a) == 3 and a[0] == 'made-up': made_up(pathlib.Path(a[1]), a[2])
    else: sys.exit(__doc__)
