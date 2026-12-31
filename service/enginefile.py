"""The files of the built-in engine: what they must be (engine/manifest.json), where they are, and whether they are whole. No network, and nothing is started.

The manifest is part of the signed app. It alone says which files ship: another build of a model needs a change there and nowhere else. The files lie beside it.
A download is complete in itself. The standard edition holds the smaller model, the extended one a larger model as well; both come from one manifest ("editions").
    look(folder)            at once: is everything there, with the right size and beginning. Good enough for every start
    check(folder)           reads all of it in pieces and compares the SHA-256. For the first start, a repair and the build
    other(folders, want)    a whole copy in another installed app, when this one is damaged
    Kept(folder, share)     the last engine that worked. After an update whose model file is damaged it is used until the app is repaired
Each look gives a dict: ok, kind, say (for the person; no path and nothing of the person), manifest, models {level: {path, adapter}}, path (of the first model) and items.
The person's own models are no concern of this file: it never looks at them and changes nothing about them. Shared with Windows, so the standard library only."""
import hashlib, json, os, pathlib, re, shutil, struct

NAME, PIECE = 'manifest.json', 4 << 20   # bytes read at a time, whatever the size of the file
AGAIN = ' Quit DENBOX AI, download it again and install it over this copy. Your chats, files and models stay as they are.'
STILL = ' Chats with the model you chose go on as before; only the help that DENBOX AI gives by itself is missing.'
SAYS = dict(ok='The built-in engine is complete.',
            part='The larger model of the built-in engine is missing or damaged, so harder questions of DENBOX AI to itself are left to the smaller one, which is complete.' + AGAIN,
            absent='This copy of DENBOX AI was made without its built-in engine, for a test. A copy from the release page has it.',
            manifest='The description of the built-in engine is damaged, so the engine is not started.' + AGAIN + STILL,
            missing='A file of the built-in engine is missing from this copy of DENBOX AI.' + AGAIN + STILL,
            size='A file of the built-in engine is not complete.' + AGAIN + STILL,
            changed='A file of the built-in engine is damaged or was changed, so the engine is not started.' + AGAIN + STILL,
            unreadable='A file of the built-in engine cannot be read. The disk may be damaged or not connected.' + AGAIN + STILL,
            fails='The built-in engine did not work on this computer when DENBOX AI tried it, so it is not used now. It is tried again after a week or after an update.' + STILL,
            stopped='The check of the built-in engine was stopped. It is done again at the next start.')


class Wrong(ValueError):
    """The manifest does not say what it has to. For the people who build the app; the person reads SAYS['manifest']."""


HEX = lambda n: lambda v: type(v) is str and bool(re.fullmatch('[0-9a-f]{%d}' % n, v))
TEXT = lambda v: type(v) is str and v == v.strip() and 0 < len(v) <= 300
PLAIN = lambda v: TEXT(v) and bool(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', v)) and not v.endswith('.')   # a file name on every system, never a path
COUNT = lambda v: type(v) is int and 0 < v < 1 << 40
WEB = lambda v: TEXT(v) and bool(re.fullmatch(r'https://[a-z0-9.-]+/[!-~]+', v))
LIST = lambda one, least=0: lambda v: type(v) is list and least <= len(v) <= 40 and all(map(one, v))
FILE = dict(file=PLAIN, bytes=COUNT, sha256=HEX(64))
MODEL = dict(FILE, level=PLAIN, name=TEXT, get=LIST(WEB, 1),   # get: where the release build fetches exactly this file. The app itself never asks there
             source=dict(FILE, repository=WEB, revision=HEX(40)), base=dict(repository=WEB, revision=HEX(40)), changes=LIST(TEXT),   # source: what the publisher gave out. changes: what was done to it since, [] for the file as published
             licence=dict(name=TEXT, file=PLAIN, sha256=HEX(64), holder=TEXT), architecture=PLAIN, quantization=PLAIN, context=COUNT,
             made=(None, dict(weights=[FILE], tool=dict(name=TEXT, get=WEB, sha256=HEX(64)), between=[FILE], commands=LIST(TEXT, 1))),   # null for a published file. Otherwise how it was made: the weights of the publisher, the tool, what came between, each command
             template=dict(sha256=HEX(64)), tokenizer=dict(kind=PLAIN, pre=PLAIN, tokens=COUNT, sha256=HEX(64)), adapter=(None, dict(FILE, base_sha256=HEX(64), get=LIST(WEB, 1), made=TEXT)),
             passed=LIST(PLAIN))   # the rules in which this model has shown on unseen examples that it helps more than the rule alone. For any other it is not asked
ITEMS = dict(instructions='instructions.txt', abilities='abilities.json')   # what the engine is told and what the app can do. In the source null; the build puts their size and SHA-256 into the manifest of the app
FIELDS = dict(v=lambda v: type(v) is int and v == 1, engine=PLAIN, least_engine=lambda v: type(v) is str and bool(re.fullmatch(r'\d+\.\d+\.\d+', v)),
              editions=dict(standard=LIST(PLAIN, 1), extended=LIST(PLAIN, 1)), edition=(None, lambda v: v in ('standard', 'extended')),   # edition: null in the source, written by the build
              models=None, items={n: (None, FILE) for n in ITEMS})


def _once(pairs):
    out = dict(pairs)
    if len(out) != len(pairs): raise Wrong('a field stands there twice')
    return out


def _fits(v, rule, at):
    if type(rule) is tuple:   # may be null
        if v is None: return
        rule = rule[1]
    if type(rule) is list:   # one or more of them
        if type(v) is not list or not 0 < len(v) <= 40: raise Wrong('%s is not as it must be' % at)
        for n, x in enumerate(v): _fits(x, rule[0], '%s[%d]' % (at, n))
        return
    if type(rule) is dict:
        if type(v) is not dict: raise Wrong('%s must be a group of fields' % at)
        for k in sorted({*rule, *v}):
            if k not in v or k not in rule: raise Wrong('%s.%s is %s' % (at, k, 'missing' if k in rule else 'not known'))
            _fits(v[k], rule[k], '%s.%s' % (at, k))
    elif rule and not rule(v): raise Wrong('%s is not as it must be' % at)


def read(text):
    """The manifest from its text (str or bytes). Every field must be there, no other, none twice; Wrong says which one is not right."""
    try: m = json.loads(text, object_pairs_hook=_once)
    except Wrong: raise
    except (ValueError, RecursionError) as e: raise Wrong('not JSON: %s' % type(e).__name__)
    _fits(m, FIELDS, 'manifest')
    if type(m['models']) is not list or not 0 < len(m['models']) <= 4: raise Wrong('manifest.models is not as it must be')
    for n, x in enumerate(m['models']):
        at = 'manifest.models[%d]' % n; _fits(x, MODEL, at); s, a = x['source'], x['adapter']
        if not x['file'].endswith('.gguf') or a and not a['file'].endswith('.gguf'): raise Wrong(at + '.file is no GGUF file')
        if not x['changes'] and (s['sha256'], s['bytes']) != (x['sha256'], x['bytes']): raise Wrong(at + ': the file is not the published one, and changes does not say what was done')
        if x['changes'] and s['sha256'] == x['sha256']: raise Wrong(at + ': a changed file cannot have the SHA-256 of the published one')
        if x['made'] and not x['changes']: raise Wrong(at + ': made says how, and changes does not say what was done')
        if x['made'] and {k: s[k] for k in FILE} not in x['made']['weights']: raise Wrong(at + ': the source is not one of the weights that it was made from')
        if not x['made'] and not s['file'].endswith('.gguf'): raise Wrong(at + ': the source is no GGUF file, and made does not say how this one came about')
        if a and a['base_sha256'] != x['sha256']: raise Wrong(at + ': the adapter was made for another file')
    levels = [x['level'] for x in m['models']]; small, large = m['editions']['standard'], m['editions']['extended']
    if len(set(levels)) != len(levels) or small != levels[:len(small)] or large != levels[:len(large)] or len(large) != len(levels): raise Wrong('the editions do not fit the models: the first ones are the standard edition, all are the extended one')
    if any(f and f['file'] != ITEMS[n] for n, f in m['items'].items()): raise Wrong('an item has another name than it must have')
    names = [n.lower() for n in [NAME, *(f['file'] for f in _files(m, levels))]]
    if len(set(names)) != len(names): raise Wrong('two files have one name')
    return m


def _files(m, levels): return [f for x in m['models'] if x['level'] in levels for f in (x, x['adapter']) if f] + [f for f in m['items'].values() if f]


def levels(m): return m['editions'][m['edition'] or 'standard']   # of the models that must be in this copy, the smallest first


def files(m): return _files(m, levels(m))   # [{file, bytes, sha256}] of everything that must be in this copy, except the licence texts


def _said(kind, **more): return dict(ok=kind in ('ok', 'part'), kind=kind, say=SAYS[kind], **more)


def _state(folder, m, wrong):
    """The answer from {file name: what is wrong with it}. Without its smallest model or its words the engine cannot work; without the larger one it can."""
    have = [x for x in m['models'] if x['level'] in levels(m)]; bad = {x['level']: wrong.get(x['file']) or x['adapter'] and wrong.get(x['adapter']['file']) for x in have}
    worst = bad[have[0]['level']] or next((wrong[f['file']] for f in m['items'].values() if f and f['file'] in wrong), None)
    if worst: return _said(worst, manifest=m)
    path = lambda f: str(folder / f['file']) if f else None
    return _said('part' if any(bad.values()) else 'ok', manifest=m, path=path(have[0]), models={x['level']: dict(path=path(x), adapter=path(x['adapter'])) for x in have if not bad[x['level']]},
                 items={n: path(f) or (str(folder / ITEMS[n]) if not m['edition'] and (folder / ITEMS[n]).is_file() else None) for n, f in m['items'].items()})


def look(folder):
    """Without reading the models: the manifest, each size, the first four bytes of a model, and all of the instructions and the abilities. The paths are absolute, so they stay right when the program changes its folder."""
    folder, wrong = pathlib.Path(os.path.abspath(folder)), {}
    try: m = read((folder / NAME).read_bytes())
    except FileNotFoundError: return _said('manifest' if any(folder.glob('*.gguf')) else 'absent')   # a build without the engine leaves the whole folder out
    except (Wrong, OSError): return _said('manifest')
    for f in files(m):
        at = folder / f['file']
        try:
            size = at.stat().st_size if at.is_file() else None
            if size != f['bytes']: wrong[f['file']] = 'missing' if size is None else 'size'
            elif f in m['items'].values() and digest(at) != f['sha256']: wrong[f['file']] = 'changed'   # small, and the engine does what stands in them: read in full every time
            elif f['file'].endswith('.gguf'):
                with open(at, 'rb') as r:
                    if r.read(4) != b'GGUF': wrong[f['file']] = 'changed'
        except OSError: wrong[f['file']] = 'unreadable'
    return _state(folder, m, wrong)


def digest(path, stop=None, told=None):
    """The SHA-256 of a file of any size with little memory, or None when stop() says so. told(bytes read so far)."""
    h, buffer = hashlib.sha256(), bytearray(PIECE); part = memoryview(buffer); done = 0
    with open(path, 'rb', buffering=0) as r:
        while n := r.readinto(buffer):
            h.update(part[:n]); done += n
            if told: told(done)
            if stop and stop(): return None
    return h.hexdigest()


def check(folder, stop=None, told=None):
    """look(), and then every byte of what is left. told(bytes read so far, bytes in all)."""
    at = look(folder)
    if not at['ok']: return at
    folder, m, wrong = pathlib.Path(os.path.abspath(folder)), at['manifest'], {}; todo = files(m); whole = sum(f['bytes'] for f in todo); before = 0
    here = {p for x in at['models'].values() for p in x.values() if p} | {str(folder / f['file']) for f in m['items'].values() if f}
    for f in todo:
        try:
            got = digest(folder / f['file'], stop, told and (lambda n, b=before: told(b + n, whole))) if str(folder / f['file']) in here else 'missing'
            if got is None: return _said('stopped', manifest=m)
            if got != f['sha256']: wrong[f['file']] = 'missing' if got == 'missing' else 'changed'
        except OSError: wrong[f['file']] = 'unreadable'
        before += f['bytes']
    return _state(folder, m, wrong)


def _same(a, b): return [(f['bytes'], f['sha256']) for f in files(a)] == [(f['bytes'], f['sha256']) for f in files(b)]


def other(folders, want, stop=None, told=None):
    """The first of these engine folders that holds the same files as the manifest `want`, whole and checked, or None. It is used where it lies, never copied."""
    for f in folders:
        at = look(f)
        if at['kind'] == 'ok' and _same(at['manifest'], want) and check(f, stop, told)['kind'] == 'ok': return at
        if stop and stop(): return None


class Kept:
    """The last engine that worked, in a folder of the data folder. An update replaces the whole app and with it the model file; when the new file is damaged or the new engine fails its
    own test, the one before goes on. Nothing is copied: share(from, to) gives the same bytes a second name (os.link on Windows, a clone on a Mac), which takes no room as long as the app
    has the same file. It takes the room of the old engine from an update until the new engine has worked once: then keep() lets the old one go.
    The change is one step: a folder is made ready under another name, and then the small file `now` is replaced, which names the folder that counts."""

    def __init__(self, folder, share): self.folder, self.share = pathlib.Path(os.path.abspath(folder)), share

    def _now(self):
        try: n = json.loads((self.folder / 'now').read_text('utf-8'))['folder']
        except (OSError, ValueError, KeyError, TypeError): return None
        return self.folder / n if type(n) is str and re.fullmatch('[0-9a-f]{16}', n) else None

    def look(self):
        """Like look(), for the kept engine; kind 'absent' if there is none."""
        at = self._now(); return look(at) if at else _said('absent')

    def use(self, app, runtime, failed=lambda at: False, barred=lambda at: False):
        """The engine to start: the one of the app if it is whole, else the kept one, else what is wrong with the one of the app. kept: which of the two it is. runtime: version of
        llama.cpp in the app, '1.2.0'. failed(at): whether exactly this engine (weights, adapter and instructions) was tried on this computer and did not work. barred(at): whether exactly these files were read in full before
        and are damaged (barred() in brain.py)."""
        new = look(app); fits = lambda m: _version(m['least_engine']) <= _version(runtime); good = lambda at: at['ok'] and fits(at['manifest']) and not failed(at) and not barred(at)
        if good(new): return dict(new, kept=False)
        old = self.look()
        if good(old): return dict(old, kept=True, say='The built-in engine of this version is damaged or does not work here, so DENBOX AI uses the one that it kept when it last worked.' + AGAIN)
        return dict(new, kept=False) if not new['ok'] else dict(_said('changed', manifest=new['manifest']), kept=False) if barred(new) else dict(_said('fails', manifest=new['manifest']), kept=False)

    def keep(self, app, proven=None):
        """The engine of the app has been checked and has worked: from now on it is the one to go back to. True if it is kept. If anything fails, the one before stays.
        proven: the manifest of the engine that worked. If other files lie there now, they are not kept."""
        at = look(app)
        if at['kind'] != 'ok' or proven and not _same(at['manifest'], proven): return False
        app = pathlib.Path(os.path.abspath(app)); raw = (app / NAME).read_bytes(); name = hashlib.sha256(raw).hexdigest()[:16]; to, now = self.folder / name, self._now()
        if now == to and look(to)['kind'] == 'ok': return True
        if check(app)['kind'] != 'ok': return False   # every byte, before the one that is good for sure goes
        part = self.folder / (name + '.part'); mark = self.folder / 'now.part'
        try:
            self.folder.mkdir(mode=0o700, parents=True, exist_ok=True); shutil.rmtree(part, ignore_errors=True); part.mkdir(mode=0o700)
            for f in files(at['manifest']): self.share(str(app / f['file']), str(part / f['file']))
            (part / NAME).write_bytes(raw)
            if look(part)['kind'] != 'ok': raise OSError('not whole')
            shutil.rmtree(to, ignore_errors=True); os.replace(part, to)
            with open(mark, 'w', encoding='utf-8') as w: json.dump(dict(folder=name), w); w.flush(); os.fsync(w.fileno())
            os.replace(mark, self.folder / 'now')
        except OSError:
            shutil.rmtree(part, ignore_errors=True); return False
        for x in self.folder.iterdir():   # only now, and only what this class made
            if x != to and re.fullmatch(r'[0-9a-f]{16}(\.part)?', x.name) and not x.is_symlink(): shutil.rmtree(x, ignore_errors=True)
        return True


def _version(v): return tuple(map(int, v.split('.')))


FIXED = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}   # bytes of each kind of value in a GGUF file; 8 is a text, 9 a list
QUANTS = {7: 'Q8_0', 10: 'Q2_K', 11: 'Q3_K_S', 12: 'Q3_K_M', 13: 'Q3_K_L', 14: 'Q4_K_S', 15: 'Q4_K_M', 16: 'Q5_K_S', 17: 'Q5_K_M', 18: 'Q6_K', 22: 'IQ3_XS', 23: 'IQ3_XXS', 24: 'IQ1_S', 26: 'IQ3_S', 27: 'IQ3_M', 28: 'IQ2_S', 29: 'IQ2_M', 30: 'IQ4_XS', 31: 'IQ1_M'}


def inside(path):
    """What the file says about itself, in the words of the manifest. The build compares both, so that the manifest is true. ValueError if it is no GGUF file."""
    size = os.path.getsize(path)
    with open(path, 'rb') as r:
        def take(n):
            if n < 0 or r.tell() + n > size or n > 1 << 26: raise ValueError('it ends too early')
            return r.read(n)
        number = lambda: struct.unpack('<Q', take(8))[0]
        def value(t, keep=True, deep=0):
            if t in FIXED: return int.from_bytes(take(FIXED[t]), 'little')
            if t == 8: v = take(number()); return v.decode('utf-8', 'replace') if keep else None
            if t != 9 or deep: raise ValueError('a kind of value nobody knows')
            inner, n = struct.unpack('<I', take(4))[0], number()
            if n * FIXED.get(inner, 8) > size - r.tell(): raise ValueError('it ends too early')
            if inner in FIXED: r.seek(n * FIXED[inner], 1)
            else:
                for _ in range(n): value(inner, False, 1)
            return n
        if take(4) != b'GGUF': raise ValueError('it does not begin like a GGUF file')
        tensors = struct.unpack('<IQ', take(12))[1]; said, words, kinds = {}, hashlib.sha256(), set()
        for _ in range(number()):
            key = take(number()).decode('utf-8', 'replace'); t = struct.unpack('<I', take(4))[0]; a = r.tell(); said[key] = value(t)
            if key in ('tokenizer.ggml.tokens', 'tokenizer.ggml.merges'):
                b = r.tell(); r.seek(a)
                while r.tell() < b: words.update(r.read(min(PIECE, b - r.tell())))
        if (kind := said.get('general.file_type')) in (0, 1, 32):   # “not packed”. llama-quantize leaves it so when it chooses a type for each part by itself, so the parts are asked
            for _ in range(tensors): take(number()); take(8 * struct.unpack('<I', take(4))[0]); kinds.add(struct.unpack('<I', take(4))[0]); take(8)
    arch = said.get('general.architecture', '')
    return dict(architecture=arch, quantization='mixed' if kinds - {0, 1, 30} else QUANTS.get(kind, 'number %s' % kind), context=said.get(arch + '.context_length'),
                template=dict(sha256=hashlib.sha256(str(said.get('tokenizer.chat_template', '')).encode()).hexdigest()),
                tokenizer=dict(kind=said.get('tokenizer.ggml.model'), pre=said.get('tokenizer.ggml.pre'), tokens=said.get('tokenizer.ggml.tokens'), sha256=words.hexdigest()))
