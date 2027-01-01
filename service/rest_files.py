"""The files of “Do the rest”: copies under new names with an index, and the way back.

There is one operation, shift: from the files that DENBOX put there to the files of another version. The first run goes from nothing to the approved names, a
change from one version to the next, Undo to the one before. An original is only ever read. A file that is there already is never replaced, and one that somebody
changed since is left alone. Every step is written down before it is done, so that a crash leaves a record that says what to finish."""
import contextlib, csv, errno, hashlib, io, json, os, pathlib, re, secrets, shutil, stat, sys, time

MOST, BYTES = 200, 200 * 2 ** 20   # files in one batch, and the size of one
WHERE = 'Named copies'
WINDOWS = os.name == 'nt'   # there a program can hold a file that it shows, so that nobody can move it
HELD = 'It is open in another program, so it was left as it is. Close it there, then finish or undo.'


class Refused(Exception):
    """Nothing was changed. The text says why."""


def _link(path):
    """Whether this is a link to another place. Windows has two kinds."""
    return os.path.islink(path) or WINDOWS and os.path.isjunction(path)


def _open(path):
    """The file itself, never what a link points to."""
    if WINDOWS and _link(path): raise OSError(errno.ELOOP, 'a link')
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NONBLOCK', 0)); s = os.fstat(fd)
    if not stat.S_ISREG(s.st_mode): os.close(fd); raise OSError(errno.EINVAL, 'not a file')
    return os.fdopen(fd, 'rb'), s


def digest(path):
    """SHA-256 of a file, or None if it is not there or cannot be read."""
    try: f, _ = _open(path)
    except OSError: return None
    with f:
        h = hashlib.sha256()
        try:
            while part := f.read(1 << 20): h.update(part)
        except OSError: return None
    return h.hexdigest()


def seen(path):
    """What is known about an original: dict(path, name, ext, sha, size, at)."""
    p = pathlib.Path(path)
    try: f, s = _open(p); f.close()
    except OSError as e: raise Refused('“%s” cannot be read. %s' % (p.name, 'It is a link to another file, and a link is not followed. Choose the file itself.' if _link(p) else 'It is not there any more.' if e.errno == errno.ENOENT else 'It may not be opened. Check its permissions.' if e.errno in (errno.EACCES, errno.EPERM) else 'It is no ordinary file.'))
    if s.st_size > BYTES: raise Refused('“%s” is larger than %d MB.' % (p.name, BYTES >> 20))
    sha = digest(p)
    if not sha: raise Refused('“%s” cannot be read.' % p.name)
    return dict(path=str(p.absolute()), name=p.name, ext=p.suffix if re.fullmatch(r'\.\w{1,10}', p.suffix) else '', sha=sha, size=s.st_size, at=time.strftime('%Y-%m-%d', time.localtime(getattr(s, 'st_birthtime', s.st_mtime))))


def unread(path, e):
    """Why no text could be read from a file, in words for the owner. e: what went wrong."""
    p = pathlib.Path(path); ext = p.suffix.lower()[1:]; what = {'pdf': 'PDF', 'docx': 'Word file', 'xlsx': 'Excel file', 'pptx': 'PowerPoint file'}.get(ext, 'file')
    try:
        with open(p, 'rb') as f: head, size = f.read(1024), os.fstat(f.fileno()).st_size
    except OSError: return 'This file could not be opened.'
    if not size: return 'This file is empty.'
    if isinstance(e, ValueError) and str(e) == 'missing': return 'This file is too large to be read here.'
    if ext == 'pdf' and type(e).__name__ in ('FileNotDecryptedError', 'WrongPasswordError', 'DependencyError'): return 'This PDF needs a password. Save a copy without the password and choose that.'
    if ext in ('docx', 'xlsx', 'pptx') and head.startswith(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'): return 'This %s needs a password or is in an older Office format.' % what
    if isinstance(e, ValueError) and type(e) is ValueError and len(str(e)) > 25: return str(e)   # said by the reader itself, for the owner
    return 'This %s is damaged and could not be opened.' % what if ext in ('pdf', 'docx', 'xlsx', 'pptx') else 'No text could be read from this file.'


def listing(folder):
    try: return sorted(n for n in os.listdir(folder) if not n.startswith('.denbox-'))
    except OSError: return []


def place(sources, folder=None):
    """Where the copies go: the folder that the owner chose, or a new one beside the originals."""
    if folder: return str(pathlib.Path(folder).absolute())
    base = pathlib.Path(sources[0]['path']).parent; n = 1
    while os.path.lexists(p := base / (WHERE if n == 1 else '%s %d' % (WHERE, n))): n += 1
    return str(p)


# ---------- the record: what was decided, what was approved and what is really there
class Record:
    """One batch on this computer. It is written as a whole or not at all."""
    def __init__(self, folder, i=None):
        self.folder = pathlib.Path(folder); self.id = i or time.strftime('%Y%m%d-%H%M%S-') + secrets.token_hex(3)
        if not re.fullmatch(r'\d{8}-\d{6}-[0-9a-f]{6}', self.id): raise Refused('This record has another name.')
        self.path = self.folder / (self.id + '.json')
        if i is None: self.v = dict(v=1, id=self.id, dest=None, made=False, sources={}, batch=None, versions=[], now={}, index=None, moving=None); return
        try: self.v = json.loads(self.path.read_text(encoding='utf-8')); assert self.v['v'] == 1 and self.v['id'] == i
        except (OSError, ValueError, KeyError, TypeError, AssertionError): raise Refused('This record cannot be read, so I can’t tell which copies belong to it. Look in the folder of the copies.')

    def save(self):
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True); new = self.path.with_suffix('.new')
        fd = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as f: json.dump(self.v, f, ensure_ascii=False); f.flush(); os.fsync(f.fileno())
        os.replace(new, self.path)


def records(folder):
    """The batches of this computer, the newest first. One that cannot be read is left out, and left as it is."""
    out = []
    for p in sorted(pathlib.Path(folder).glob('*.json'), reverse=True)[:200]:
        with contextlib.suppress(Refused): out.append(Record(folder, p.stem))
    return out


# ---------- one operation
def _mark(src, dst):
    """The mark of the system that a file came from the internet stays on its copy."""
    if WINDOWS:   # a second stream of the file. A disk that has none, such as a USB stick, loses it, as when Explorer copies
        with contextlib.suppress(OSError):
            with open(str(src) + ':Zone.Identifier', 'rb') as f: mark = f.read(4096)
            with open(str(dst) + ':Zone.Identifier', 'wb') as f: f.write(mark)
        return
    if sys.platform != 'darwin': return
    import ctypes
    c = ctypes.CDLL(None, use_errno=True); name = b'com.apple.quarantine'; a, b = os.fsencode(src), os.fsencode(dst); buf = ctypes.create_string_buffer(4096)
    c.getxattr.restype = ctypes.c_ssize_t; n = c.getxattr(a, name, buf, ctypes.c_size_t(4096), ctypes.c_uint32(0), 1)
    if n > 0 and c.setxattr(b, name, buf, ctypes.c_size_t(n), ctypes.c_uint32(0), 1): raise OSError(ctypes.get_errno(), 'mark')


def _copy(src, dst, sha):
    """A copy of exactly the approved bytes. False if the original is no longer what was approved."""
    try: f, s = _open(src)
    except OSError: return False
    h = hashlib.sha256()
    with f, open(dst, 'xb') as out:
        while part := f.read(1 << 20): h.update(part); out.write(part)
        out.flush(); os.fsync(out.fileno())
    if h.hexdigest() != sha or digest(dst) != sha: os.unlink(dst); return False
    _mark(src, dst); os.utime(dst, (s.st_atime, s.st_mtime)); return True


def _put(staged, final):
    """Gives a finished file its name. False if the name is taken: nothing is ever replaced."""
    try: os.link(staged, final)
    except FileExistsError: return False
    except OSError as e:   # a disk without hard links
        if e.errno not in (errno.EPERM, errno.ENOTSUP, errno.EOPNOTSUPP, errno.EMLINK, errno.EXDEV, errno.ENOSYS, errno.EINVAL, errno.EACCES): raise
        try: out = open(final, 'xb')
        except FileExistsError: return False
        with out, open(staged, 'rb') as f: shutil.copyfileobj(f, out); out.flush(); os.fsync(out.fileno())
        shutil.copystat(staged, final)
    os.unlink(staged); return True


def _take(final, stage, sha):
    """Takes a file of DENBOX away: 'gone', 'missing' if it is not there, 'edited' if it is no longer the file that DENBOX put there, 'held' if a program on Windows has it open. The last two stay."""
    if not os.path.lexists(final): return 'missing'
    if digest(final) != sha: return 'edited'
    away = stage / ('away-' + secrets.token_hex(6))
    try: os.rename(final, away)
    except PermissionError:
        if WINDOWS: return 'held'
        raise
    if digest(away) == sha: os.unlink(away); return 'gone'
    if not _put(away, final): raise OSError(errno.EEXIST, 'The changed file is now %s' % away)   # somebody wrote to it in this very moment
    return 'edited'


def cell(v):
    """Text for a table: a program that opens it must not take a value for a formula."""
    v = '' if v is None else ' '.join(str(v).split()); return "'" + v if re.match(r'[=+\-@\t]', v) and not re.fullmatch(r'-?[\d.,]+', v) else v


HEAD = ('Original file', 'Result', 'New name', 'Reason')
def table(rows, columns=()):
    """The index: one line for every file of the batch, also for those without a copy."""
    f = io.StringIO(); w = csv.writer(f, lineterminator='\r\n'); w.writerow([*HEAD, *map(cell, columns), 'SHA-256 of the contents'])
    for r in rows: w.writerow([cell(r['source']), cell(r['result']), cell(r['name']), cell(r['why']), *(cell(r['values'].get(c)) for c in columns), r['sha']])
    return ('\ufeff' + f.getvalue()).encode('utf-8')


def _index_name(folder, taken=()):
    n = 1
    while os.path.lexists(os.path.join(folder, name := 'Index.csv' if n == 1 else 'Index (%d).csv' % n)) or name.casefold() in taken: n += 1
    return name


def shift(rec, want, rows=None, columns=(), stop=lambda: False, tell=lambda n, of: None, label='', _crash=lambda at: None):
    """Brings the folder from what is there (rec.v['now']) to `want`: {id: name}. rows(results) gives the lines of the index, or rows is None for no index.
    Returns dict(state='done' | 'partial' | 'stopped', items={id: result}, index). Calling it again with the same `want` finishes what was not finished."""
    v = rec.v; dest = pathlib.Path(v['dest']); again = v['moving'] and v['moving']['want'] == want
    if _link(dest) or dest.exists() and not dest.is_dir(): raise Refused('The place for the copies is not a folder.')
    for i, name in want.items():
        if i not in v['sources'] or os.path.basename(name) != name or '/' in name or '\\' in name or name in ('', '.', '..'): raise Refused('A name is not one for a file in this folder.')
    if len({n.casefold() for n in want.values()}) != len(want): raise Refused('Two files would have the same name.')
    for i, x in list(v['now'].items()):   # a copy that somebody deleted is not there: it is made again, and nothing goes on saying that it is there
        if i in want and not os.path.lexists(dest / x['name']): del v['now'][i]
    room = sum(v['sources'][i]['size'] for i, n in want.items() if v['now'].get(i, {}).get('name') != n); base = dest if dest.exists() else dest.parent
    if not base.is_dir(): raise Refused('The place for the copies is not there any more.')
    if shutil.disk_usage(base).free < room + (50 << 20): raise Refused('There is not enough free space for the copies.')
    if not again: v['moving'] = dict(want=want, placing=[], label=label, at=time.strftime('%Y-%m-%dT%H:%M:%S')); v['made'] = v['made'] or not dest.exists(); rec.save()
    m = v['moving']; _crash('noted'); dest.mkdir(mode=0o755, exist_ok=True); stage = dest / ('.denbox-' + v['id'])
    if _link(stage): raise Refused('The folder for unfinished files is a link.')
    if stage.exists():   # left by a run that did not finish: only files under names of this kind are cleared, and one that was being taken away goes back
        for p in stage.iterdir():
            if p.name.startswith('away-'):
                sha = digest(p); known = [x for x in [*v['now'].values(), v['index']] if x and x['sha'] == sha]
                if known: _put(p, dest / known[0]['name']) or p.unlink()
                else: raise Refused('“%s” holds a file that somebody changed. Look at it first.' % stage)
            elif p.name.startswith('new-'): p.unlink()
    stage.mkdir(mode=0o700, exist_ok=True); out = {}; ended = False
    if again:   # what the run before had already put in its place, by its own notes
        for i in m['placing']:
            if i in want and i not in v['now'] and digest(dest / want[i]) == v['sources'][i]['sha']: v['now'][i] = dict(name=want[i], sha=v['sources'][i]['sha'])
    todo = [i for i, n in want.items() if v['now'].get(i, {}).get('name') != n]; ready = {}
    for n, i in enumerate(todo):   # first every copy, complete and checked, under a name that nobody sees
        if stop(): ended = True; break
        tell(n, len(todo)); s = v['sources'][i]; new = stage / ('new-' + secrets.token_hex(6))
        if WINDOWS and len(str(dest / want[i])) > 259: out[i] = dict(state='failed', why='With its folder this name is too long for Windows. Choose a place with a shorter path, or a shorter name.'); continue
        try:
            if _copy(s['path'], new, s['sha']): ready[i] = new
            else: out[i] = dict(state='changed', why='The original was changed or moved after you approved the name.')
        except OSError as e: out[i] = dict(state='failed', why=_said(e)); new.unlink(missing_ok=True)
        _crash('copied')
    if not ended:
        for i, was in list(v['now'].items()):   # then what goes away, or gets another name
            if want.get(i) == was['name']: out[i] = dict(state='kept' if digest(dest / was['name']) == was['sha'] else 'edited', name=was['name']); continue
            if i in want and i not in ready: continue
            how = _take(dest / was['name'], stage, was['sha']); _crash('taken')
            if how == 'edited': out[i] = dict(state='edited', name=was['name'], why='It was changed after DENBOX made it, so it was left as it is.'); ready.pop(i, None) and None
            elif how == 'held': out[i] = dict(state='held', name=was['name'], why=HELD); ready.pop(i, None) and None
            else: v['now'].pop(i); rec.save(); out[i] = dict(state='removed' if how == 'gone' else 'missing', name=was['name'])
        for i, new in list(ready.items()):
            if stop(): ended = True; break
            m['placing'] = [*m['placing'], i]; rec.save(); _crash('placing')
            try: ok = _put(new, dest / want[i]); why = 'Another file with this name is there now. It was not replaced.'
            except OSError as e: ok, why = False, _said(e)
            _crash('put')
            if ok: v['now'][i] = dict(name=want[i], sha=v['sources'][i]['sha']); out[i] = dict(state='made', name=want[i]); rec.save()
            else: out[i] = dict(state='taken', why=why); m['placing'].remove(i)
        for i, x in out.items():   # read again from the disk: a name in a list is no proof
            if x['state'] == 'made' and digest(dest / x['name']) != v['sources'][i]['sha']: x.update(state='failed', why='The copy could not be confirmed after it was made.')
    if ended:
        for i in todo: out.setdefault(i, dict(state='waiting', why='You stopped before this one.'))
    idx = _index(rec, dest, stage, None if rows is None else table(rows(out), columns)); _crash('index')
    for p in stage.glob('new-*'): p.unlink()
    with contextlib.suppress(OSError): stage.rmdir()
    good = not ended and all(x['state'] in ('made', 'kept', 'removed', 'missing') for x in out.values()) and all(i in v['now'] for i in want) and idx not in ('edited', 'held'); held = idx == 'held' or any(x['state'] == 'held' for x in out.values())
    if good or not ended and not held: v['moving'] = None   # what a program holds can be finished later
    if not want and not v['now'] and not v['index'] and v['made']:
        with contextlib.suppress(OSError): (dest / '.DS_Store').unlink(missing_ok=True) if listing(dest) == ['.DS_Store'] else None; dest.rmdir()   # only an empty folder goes
    rec.save(); return dict(state='stopped' if ended else 'done' if good else 'partial', held=held, items=out, index=dict(v['index'] or {}, how=idx))


def _index(rec, dest, stage, data):
    """The index of what is there now. One that somebody changed stays, and the new one gets another name."""
    v = rec.v; old, how = v['index'], 'none'
    if data is not None and old and hashlib.sha256(data).hexdigest() == old['sha'] and digest(dest / old['name']) == old['sha']: return 'kept'
    if old:
        how = _take(dest / old['name'], stage, old['sha'])
        if how == 'held': return how
        v['index'] = None; rec.save()
    if data is None: return how
    new = stage / 'new-index'; new.unlink(missing_ok=True)
    with open(new, 'xb') as f: f.write(data); f.flush(); os.fsync(f.fileno())
    sha = hashlib.sha256(data).hexdigest()
    for _ in range(20):
        name = _index_name(dest, {x['name'].casefold() for x in v['now'].values()})
        if _put(new, dest / name): v['index'] = dict(name=name, sha=sha); rec.save(); return 'edited' if how == 'edited' else 'made'
    raise OSError(errno.EEXIST, 'index')


def _said(e):
    return {errno.ENOSPC: 'The disk is full.', errno.EACCES: 'This folder does not allow it.', errno.EPERM: 'This folder does not allow it.', errno.EROFS: 'This disk can only be read.', errno.ENAMETOOLONG: 'The name is too long for this disk.'}.get(e.errno, 'The computer refused it (%s).' % (e.strerror or 'unknown'))


def checked(rec):
    """What is really there: {id: 'same' | 'edited' | 'missing'}, and the same for the index."""
    dest = pathlib.Path(rec.v['dest'] or '.'); one = lambda x: 'missing' if not os.path.lexists(dest / x['name']) else 'same' if digest(dest / x['name']) == x['sha'] else 'edited'
    return {i: one(x) for i, x in list(rec.v['now'].items())}, rec.v['index'] and one(rec.v['index'])


def originals(rec):
    """What can be said about the originals, from reading each of them again now."""
    changed, lost = [], []
    for s in rec.v['sources'].values():
        now = digest(s['path'])
        if now != s['sha']: (changed if now else lost).append('“%s”' % s['name'])
    if not changed and not lost: return 'Your originals are as they were.'
    some = lambda names: ', '.join(names[:3]) + (' and %d more' % (len(names) - 3) if len(names) > 3 else '')
    return ' '.join(filter(None, (changed and 'Not as when you chose %s: %s. DENBOX only reads originals, so look what else changed %s.' % (('it', some(changed), 'it') if len(changed) == 1 else ('them', some(changed), 'them')),
                                  lost and 'I can’t tell whether %s as before: %s could not be read now.' % ('this original is' if len(lost) == 1 else 'these originals are', some(lost)))))


def rescue(rec, i):
    """A new copy of the approved original beside one that somebody changed: the owner has both."""
    v = rec.v; was = v['now'].get(i); s = v['sources'][i]
    if not was: raise Refused('There is no copy of this file.')
    dest = pathlib.Path(v['dest']); stem, n = was['name'][:len(was['name']) - len(s['ext'])] if s['ext'] else was['name'], 1
    new = dest / ('.denbox-' + secrets.token_hex(6))
    if not _copy(s['path'], new, s['sha']): raise Refused('The original was changed or moved, so there is nothing to copy.')
    try:
        while not _put(new, dest / (name := '%s (as approved%s)%s' % (stem, '' if n == 1 else ' %d' % n, s['ext']))):
            n += 1
            if n > 99: raise Refused('There are too many copies of this file already.')
    finally: new.unlink(missing_ok=True)
    return name
