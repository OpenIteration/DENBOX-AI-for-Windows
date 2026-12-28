"""Files from strangers: what may come in, and reading them. The reading itself is done by reader.py in a container without any right, with limits for time,
memory and size. There is no way around it: when Windows does not make the container, the file is not read, and the person is told."""
import contextlib, hashlib, json, os, pathlib, sys, threading, uuid
from typing import NamedTuple

import engine, office, places

BIGGEST, MOST = 50_000_000, 10   # bytes of one file, and files of one message
PAGES, SCANS, SECONDS, MEMORY = 40, 20, 120, 1_500_000_000   # pages, recognised pages and time for one attached file; bytes of memory for reading it
NAME, DRAFTS = 'DENBOX.AI.Reader', pathlib.Path('drafts')
APP = pathlib.Path(__file__).resolve().parent.parent
LINE, SAID, ALL = 1 << 20, 4_000_000, 64_000_000   # the longest line that is believed, and the most characters of text and bytes of everything; what comes out of the container is not trusted. reader.py stays below by itself
IMAGE = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.bmp': 'image/bmp', '.tif': 'image/tiff', '.tiff': 'image/tiff', '.heic': 'image/heic', '.heif': 'image/heif'}
BEGINS = {'.png': b'\x89PNG\r\n\x1a\n', '.jpg': b'\xff\xd8\xff', '.jpeg': b'\xff\xd8\xff', '.webp': b'RIFF', '.bmp': b'BM', '.tif': (b'II*\0', b'MM\0*'), '.tiff': (b'II*\0', b'MM\0*')}
CODE = {'.py', '.js', '.mjs', '.ts', '.tsx', '.jsx', '.swift', '.java', '.kt', '.c', '.h', '.cpp', '.hpp', '.cs', '.go', '.rs', '.rb', '.php', '.sh', '.zsh', '.ps1', '.bat', '.sql', '.html', '.css', '.scss', '.xml',
        '.yaml', '.yml', '.toml', '.ini', '.log', '.tex', '.r', '.lua'}
TEXT = {'.txt', '.md', '.markdown', '.csv', '.tsv', '.json'} | CODE
SOUND = {'.wav', '.m4a', '.mp3', '.aiff', '.mp4', '.mov', '.wma', '.wmv', '.avi', '.mkv', '.flac', '.ogg'}
OLD = {'.doc': '.docx', '.xls': '.xlsx', '.ppt': '.pptx'}
KNOWN = {*IMAGE, *TEXT, *office.MAIN, '.pdf'}
NOT_MADE = 'Windows did not let DENBOX AI make the protected place in which files are read, so the file was not opened.'
LANGUAGE = 'Windows has no text recognition for your languages. You can add it in Settings, Time & language, Language & region, Add a language'

REFUSED = dict(   # why nothing of a file could be read
    binary='This file is not plain text.', damaged='This file is damaged and could not be opened.', locked='This file needs a password. Save a copy without the password and attach that.',
    large='This file is unusually large inside, so it was not read.', deep='This file is nested too deeply inside, so it was not read.', unlike='The contents do not match the kind of file that its name says.',
    pixels='This picture has too many pixels.', picture='This picture could not be read. It may be damaged or not complete, or Windows needs an extension for this kind of picture.',
    language=LANGUAGE + '.', windows='Windows could not read this file.', time='Reading this file took too long, so it was stopped.', broken='The file broke the program that reads it, so nothing was read. The rest of DENBOX AI is not affected.')
MISSING = dict(   # why a page, or a part of it, is not in the text
    empty='no readable text was found', part='a picture on it could not be read', scans='a picture, and text recognition stops after {scans} pages of a file', language='a picture. ' + LANGUAGE, picture='could not be read', pixels='a picture with too many pixels', torn='this picture is damaged or not complete, so a part of its text may be missing',
    windows='could not be read', damaged='could not be read', locked='could not be read', long='cut, because the file has too much text', time='not read, because reading took too long', broken='not read, because the file broke the program that reads it')
NOTES = dict(   # what a file holds besides the text that was read
    encoding='The file is not Unicode; it was read in the old Windows encoding, so some signs may be wrong.', first='Only the first picture in the file was read.', notes='Footnotes were not read.', comments='Comments were not read.',
    margins='Headers and footers were not read.', speaker='Speaker notes were not read.', pictures='Pictures in the file were not read.', charts='Charts and diagrams were not read.', embedded='Files inside this file were not read.',
    boxes='Text boxes and drawings on the sheets were not read.', formulas='Some formulas were saved without a result and are shown as formulas.', rows=f'Only the first {office.ROWS:,} rows were read.')


class Refused(ValueError):
    """A sentence for the person."""


class Page(NamedTuple):
    number: int
    name: str = ''
    text: str = ''
    seen: bool = False   # recognised in a picture
    missing: str = ''   # a code of MISSING


class Found(NamedTuple):
    unit: str   # 'Page', 'Slide', 'Sheet', or '' for a file without parts
    total: int
    pages: list
    notes: list
    limits: dict

    def text(self):
        """The text as the model gets it, every part with its number, as on the Mac."""
        if not self.unit: return '\n'.join(p.text for p in self.pages)
        return '\n'.join(f'{self.head(p)}: {p.text}' for p in self.pages if p.text.strip())

    def head(self, page): return f'{self.unit} {page.number}' + (f' ({page.name})' if page.name else '')

    def gaps(self):
        """Everything that is not in the text, in sentences."""
        why, out = {}, []
        for p in self.pages:
            if p.missing: why.setdefault(p.missing, []).append(p.number)
        if self.total > len(self.pages): out.append(f'Only the first {len(self.pages)} of {self.total} {self.unit.lower()}s were read.')
        for code, numbers in why.items():
            said = MISSING[code].format(**self.limits)
            out.append(f'{self.unit}{"s" * (len(numbers) > 1)} {spans(numbers)}: {said}.' if self.unit else said[0].upper() + said[1:] + '.')
        return out + [NOTES[n] for n in self.notes]

    def seen(self):
        """What the reader of a recognised text has to know."""
        numbers = [p.number for p in self.pages if p.seen and p.text.strip()]
        if not numbers: return ''
        return ('The text' if not self.unit else f'The text of {self.unit.lower()}{"s" * (len(numbers) > 1)} {spans(numbers)}') + ' was recognized in a picture, so letters and numbers may be wrong.'


def spans(numbers):
    """1-3, 7"""
    out = []
    for n in numbers:
        if out and n == out[-1][1] + 1: out[-1][1] = n
        else: out.append([n, n])
    return ', '.join(str(a) if a == b else f'{a}-{b}' for a, b in out)


# ---- the reader

made = threading.Lock()
ready = None   # (container, environment), when it is there


def place():
    """The container of the reader. The app's own files are opened to it once for each start of the app."""
    global ready
    import container, guard
    with made:
        if not ready:
            box = container.Container(NAME, 'Reads files for DENBOX AI')
            guard.open_app(container.raw(box.sid), ('runtime', 'service'))
            own = os.path.join(box.folder, 'Temp')
            ready = box, {k: os.environ[k] for k in engine.KEPT if k in os.environ} | dict(LOCALAPPDATA=os.environ['LOCALAPPDATA'], TEMP=own, TMP=own)
        return ready


class Fenced:
    """The reader in its container. end() may come from any thread and ends it at once."""
    def __init__(self):
        import container
        self.box, env = place()
        self.lock, self.job = threading.Lock(), container.job(MEMORY)
        try: self.run = container.Process([sys.executable, '-I', '-S', '-B', '-X', 'utf8', str(APP / 'service' / 'reader.py')], env, APP / 'service', self.box, self.job, alone=True)
        except BaseException: self.end(); raise
        self.stdin, self.stdout, self.inside = self.run.stdin, self.run.stdout, self.box.text

    def end(self):
        import container
        with self.lock: job, self.job = self.job, None
        if job: container.kernel.CloseHandle(job)

    def gone(self):
        """After end(): everything of it is given back."""
        import container
        self.run.wait(10)
        container.kernel.CloseHandle(self.run.handle)


class Reader:
    """Reads one file, on the thread that calls read(). Any thread may stop() it, from the first moment on."""
    def __init__(self): self.lock, self.why, self.run, self.much = threading.Lock(), '', None, False

    def stop(self, why='stopped'):
        with self.lock:
            self.why = self.why or why
            if self.run: self.run.end()

    def read(self, raw, ext, pages=PAGES, scans=SCANS, seconds=SECONDS):
        """Found. Raises Refused with the reason when nothing could be read, and engine.Stopped after stop().
        When a PDF broke the reader, it is read once more without recognition, in what is left of the time: the pages with a text of their own are kept then."""
        limits, clock = dict(pages=pages, scans=scans), threading.Timer(seconds, self.stop, ['time'])
        clock.daemon = True
        try:
            unit, total, got, notes, end = self.once(clock, raw, ext, limits)
            if end == 'gone' and not self.why and ext == '.pdf' and scans:
                with contextlib.suppress(Refused):
                    _, count, more, notes, end = self.once(clock, raw, ext, limits | dict(scans=0))
                    unit, total = 'Page', max(total, count)
                    got += [p._replace(missing='broken') if p.missing == 'scans' else p for p in more[len(got):]]
        finally: clock.cancel()
        if self.why == 'stopped' and end != 'whole': raise engine.Stopped()
        code = 'time' if self.why == 'time' and end != 'whole' else 'broken'
        if (end != 'whole' or any(p.missing == 'broken' for p in got)) and not any(p.text.strip() for p in got): raise Refused(REFUSED[code])
        if end != 'whole': got += [Page(n, missing=code) for n in range(len(got) + 1, min(total, pages) + 1)]
        return Found(unit, total, got, notes, limits)

    def once(self, clock, raw, ext, limits):
        """What one reader says of the file. The time counts from the first one that is there."""
        try: run = Fenced()
        except (OSError, KeyError) as e:
            print('the reader:', type(e).__name__, getattr(e, 'winerror', None) or getattr(e, 'errno', None) or 0, file=sys.stderr, flush=True)
            raise Refused(NOT_MADE) from None
        with self.lock:
            self.run = run
            if self.why: run.end()
        if clock.ident is None: clock.start()
        try: return self.hear(run, raw, ext, limits)
        finally:
            with self.lock: self.run = None
            run.end()
            for pipe in (run.stdin, run.stdout):
                with contextlib.suppress(OSError): pipe.close()
            run.gone()

    def hear(self, run, raw, ext, limits):
        """(unit, total, pages, notes, how it ended): 'whole', 'gone' in the middle, or 'odd' for something that a sound reader never says."""
        first = next(self.lines(run), {})
        if first.get('inside', '') != run.inside:   # before the file is given to it
            if not self.why: print('the reader: not inside', file=sys.stderr, flush=True)
            raise self.ended(Refused(NOT_MADE))
        with contextlib.suppress(OSError, ValueError):   # it is gone; the lines say why
            run.stdin.write(json.dumps(dict(ext=ext, kind='image' if ext in IMAGE else '', size=len(raw), **limits)).encode() + b'\n')
            run.stdin.write(raw)
            run.stdin.flush()
        unit, total, pages, text, notes, end, left = '', 0, [], [], [], 'gone', SAID
        for x in self.lines(run):
            try:
                if 'text' in x:
                    text.append(str(x['text']))
                    left -= len(text[-1])
                    if left < 0: raise self.ended(Refused(REFUSED['broken']))   # a sound reader never says so much, so nothing of it is believed; read() ends it
                elif 'total' in x: unit, total = x['unit'] if x['unit'] in ('Page', 'Slide', 'Sheet') else '', min(max(int(x['total']), 0), 1_000_000)
                elif 'page' in x:
                    if len(pages) >= limits['pages'] or x['page'] != len(pages) + 1: end = 'odd'; break
                    pages.append(Page(x['page'], ' '.join(str(x['name']).split())[:100], ''.join(text), x['seen'] is True, x['missing'] if x['missing'] in MISSING else 'broken' if x['missing'] else ''))
                    text = []
                elif 'refused' in x:
                    if x.get('number'): print('the reader: Windows says', f'{int(x["number"]) & 0xffffffff:#010x}', file=sys.stderr, flush=True)
                    raise self.ended(Refused(REFUSED.get(x['refused'], REFUSED['broken'])))
                elif x.get('end') is True: notes, end = [n for n in x['notes'] if n in NOTES], 'whole'
            except (KeyError, TypeError, AttributeError, OverflowError): end = 'odd'; break
        if self.much: raise self.ended(Refused(REFUSED['broken']))
        return unit, total, pages, notes, end

    def ended(self, other): return engine.Stopped() if self.why == 'stopped' else Refused(REFUSED['time']) if self.why == 'time' else other

    def lines(self, run):
        with contextlib.suppress(OSError, ValueError, RecursionError):
            size = 0
            while line := run.stdout.readline(LINE):
                size += len(line)
                if size > ALL: self.much = True; return
                if line.startswith(b'{') and isinstance(x := json.loads(line), dict): yield x


# ---- what may come in

def kind(raw, ext):
    """What the file is, by its first bytes and not only its name."""
    head, said = raw[:64], 'The contents do not match a %s file.' % ext.upper()[1:]
    if ext in IMAGE:
        if head.startswith(BEGINS[ext]) and (ext != '.webp' or head[8:12] == b'WEBP') if ext in BEGINS else head[4:8] == b'ftyp': return 'image'
        raise Refused(said)
    if ext == '.pdf':
        if b'%PDF-' in raw[:1024]: return 'pdf'
        raise Refused(said)
    if ext in office.MAIN:
        if head.startswith(b'PK\x03\x04'): return 'office'
        if head.startswith(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'): raise Refused(f'This document needs a password or is in an older Office format. Save an unprotected {ext.upper()[1:]} copy and attach that.')   # the container of both
        raise Refused(said)
    return 'text'


def clean(name):
    """The name alone, without its folder, as one short line. The ending stays, for it says what kind of file it is."""
    name = ' '.join(''.join(c if c.isprintable() else ' ' for c in name.replace('\\', '/').rsplit('/', 1)[-1]).split())
    ending = pathlib.PurePath(name).suffix
    if len(name) > 160: name = name[:160 - len(ending)] + ending if len(ending) < 11 else name[:160]
    return name or 'file'


def fits(name, size):
    """The ending of a file that may come in by its name and size."""
    ext = pathlib.PurePath(clean(name)).suffix.lower()
    if ext in OLD: raise Refused(f'This is an older Office format. Save it as {OLD[ext].upper()[1:]} and attach that.')
    if ext in SOUND: raise Refused('Sound and video cannot be attached on Windows yet.')
    if ext not in KNOWN: raise Refused(f'{ext.upper()[1:] or "These"} files cannot be attached.')
    if not size: raise Refused('This file is empty.')
    if size > BIGGEST: raise Refused('Files can be up to 50 MB.')
    return ext


def taken(path):
    """(name, bytes) of a file that the person chose in a window of Windows."""
    name = clean(path)
    try:
        with places.read(path, picked=True) as file:
            fits(name, size := os.fstat(file.fileno()).st_size)
            raw = file.read(BIGGEST + 1)
    except places.Refused as e: raise Refused(str(e)) from None
    except OSError: raise Refused('This file could not be opened. It may be in use by another program.') from None
    if len(raw) != size: raise Refused('This file is just being changed by another program. Try again.')
    return name, raw


def human(size): return f'{size} bytes' if size < 1000 else f'{size / 1000:.0f} KB' if size < 1_000_000 else f'{size / 1_000_000:.1f} MB'


def keep(name, raw):
    """A copy in the drafts, and the card for the message box. The original is not touched."""
    name, ext = clean(name), fits(name, len(raw))
    card = dict(id=uuid.uuid4().hex, name=name, size=len(raw), label=human(len(raw)), kind=kind(raw, ext), sha256=hashlib.sha256(raw).hexdigest(), ext=ext)
    card |= dict(file=card['id'] + ext, mime=IMAGE.get(ext) or {'.pdf': 'application/pdf'}.get(ext) or ('application/zip' if card['kind'] == 'office' else 'text/plain'))
    DRAFTS.mkdir(mode=0o700, exist_ok=True)
    try: (DRAFTS / card['file']).write_bytes(raw)
    except OSError:
        (DRAFTS / card['file']).unlink(missing_ok=True)
        raise Refused('The file could not be copied. Check the free space on this PC.') from None
    return card
