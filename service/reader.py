"""Reads one file that came from a stranger.   python -I -S -B reader.py

files.py starts this in a container without any right: no network, no file of the person, a limit for memory, and it is ended when it takes too long. The file
comes in through the pipe, so not even its folder has to be opened to the container. Out go lines of JSON, page by page, so that what was
read is not lost when a later page breaks the reader. What cannot be read is a code; files.py has the sentences."""
import json, locale, os, pathlib, re, sys, zlib

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ocr, office

PIECE, WHOLE = 80_000, 4_000_000   # characters in one line, and of one file. A character takes at most twelve bytes in a line, and files.py believes no line over a million
FEW, LARGE = 60, 250_000   # characters of a page that is a scan with, say, a stamped number; and pixels of a picture that may hold text
FIELDS = 2000   # of a form, on one page


class Refused(Exception): pass


class Out:
    def __init__(self, to): self.to, self.left = to, WHOLE

    def say(self, **x): self.to.write(json.dumps(x).encode() + b'\n'); self.to.flush()

    def page(self, number, text='', name='', seen=False, missing=''):
        """`seen`: recognised in a picture. `missing`: why this page or a part of it is not here."""
        text = re.sub('[\0-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]', '', text)
        if len(text) > self.left: text, missing = text[:self.left], missing or 'long'
        self.left -= len(text)
        for at in range(0, len(text), PIECE): self.say(text=text[at:at + PIECE])
        self.say(page=number, name=name[:200], seen=seen, missing=missing)


def plain(raw, out):
    """Text files. What is not Unicode is read as this PC writes older files, or else as a Western one does, and the person is told."""
    notes = []
    try: text = raw.decode('utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8-sig')
    except UnicodeDecodeError:
        if re.search(b'[\0-\x08\x0e-\x1a\x1c-\x1f]', raw): raise Refused('binary') from None
        try: text = raw.decode(locale.getencoding())   # of Windows itself, also when Python runs with UTF-8
        except (UnicodeDecodeError, LookupError): text = raw.decode('cp1252', 'replace')
        notes.append('encoding')
    if '\0' in text: raise Refused('binary')
    out.say(unit='', total=1)
    out.page(1, text.replace('\r\n', '\n').replace('\r', '\n'))
    return notes


def documents(raw, out, ext, most):
    pages, notes = {'.docx': office.word, '.pptx': office.slides, '.xlsx': office.sheets}[ext](raw)
    out.say(unit={'.docx': '', '.pptx': 'Slide', '.xlsx': 'Sheet'}[ext], total=len(pages))
    for n, (name, rows) in enumerate(pages[:most], 1): out.page(n, '\n'.join(rows), name)
    return notes


def torn(raw):
    """Whether a picture certainly ends too early or is damaged. Windows shows what there is of one and does not say so. False for whatever is not known."""
    if raw.startswith(b'\x89PNG'):
        at = 8
        while at + 12 <= len(raw):
            end = at + 12 + int.from_bytes(raw[at:at + 4], 'big')
            if end > len(raw) or zlib.crc32(memoryview(raw)[at + 4:end - 4]) != int.from_bytes(raw[end - 4:end], 'big'): return True
            if raw[at + 4:at + 8] == b'IEND': return False
            at = end
        return True
    if raw.startswith(b'\xff\xd8'):
        at = 2
        while raw[at:at + 1] == b'\xff':   # the parts before the picture, which can hold a smaller one with an end of its own
            if raw[at + 1:at + 2] == b'\xff': at += 1; continue
            if raw[at + 1:at + 2] == b'\xda': return b'\xff\xd9' not in raw[at:]
            at += 2 + max(int.from_bytes(raw[at + 2:at + 4], 'big'), 2)
        return at >= len(raw)
    if raw.startswith(b'RIFF'): return int.from_bytes(raw[4:8], 'little') + 8 > len(raw)
    if raw.startswith(b'BM'): return int.from_bytes(raw[2:6], 'little') > len(raw)
    return False


def picture(raw, out):
    out.say(unit='', total=1)
    text, count = ocr.Eyes().picture(ocr.stream(raw))
    bad = torn(raw)
    if bad and not text: raise Refused('picture')
    out.page(1, text, seen=True, missing='torn' if bad else '' if text else 'empty')
    return ['first'] if count > 1 else []


class Scans:
    """Recognition of the pages of one PDF, begun with the first page that needs it. `left`: how many more."""
    def __init__(self, raw, left): self.raw, self.left, self.pages, self.why = raw, left, None, ''

    def open(self):
        if not self.pages:
            if self.why: raise ocr.Failed(self.why)
            try: self.pages = ocr.Pages(self.raw, ocr.Eyes())
            except ocr.Failed as e: self.why = e.code; raise
        return self.pages

    def read(self, number):
        """(text, why there is none)"""
        if not self.left: return '', 'scans'
        self.left -= 1
        try: text = self.open().text(number)
        except ocr.Failed as e: return '', e.code
        return text, '' if text else 'empty'


def own(raw):
    """A PDF through pypdf, or None when only Windows can open it. pypdf is a part of the app that is loaded nowhere but here."""
    if (more := HERE.parent / 'runtime' / 'Lib' / 'site-packages').is_dir(): sys.path.append(str(more))   # -S leaves it out
    import io, logging, pypdf
    logging.disable()   # it writes about every oddity of a file, with words from it
    try:
        reader = pypdf.PdfReader(io.BytesIO(raw))
        if reader.is_encrypted and not reader.decrypt(''): raise Refused('locked')
        len(reader.pages)
    except (Refused, MemoryError): raise
    except pypdf.errors.DependencyError: return None   # locked without a password, in a way that pypdf needs another library for
    except Exception: raise Refused('damaged') from None   # it raises many kinds, also RecursionError
    return reader


def filled(page):
    """What was typed into the fields of a form, and notes written on the page, as far as they are visible. pypdf leaves both out of the text."""
    out = []
    for a in list(page.get('/Annots') or ())[:FIELDS]:
        try:
            a = a.get_object()
            if int(a.get('/F', 0)) & 34: continue   # hidden
            if a.get('/Subtype') == '/FreeText': name, value = 'Note on the page', a.get('/Contents')
            elif a.get('/Subtype') == '/Widget':
                chain = [a]
                while (up := chain[-1].get('/Parent')) is not None and len(chain) < 20: chain.append(up.get_object())
                has = lambda key: next((c[key] for c in chain if key in c), None)   # a field can leave it to the one above it
                kind, value, what = has('/FT'), has('/V'), int(has('/Ff') or 0)
                name = has('/TU') or has('/T') or 'A field without a name'
                if kind == '/Sig' or what & 1 << 13 or kind == '/Btn' and what & 1 << 16: continue   # a signature, a password, a button to press
                if kind == '/Btn':
                    value = a.get('/AS') or value
                    if value in (None, '/Off'): continue
                    value = 'ticked' + ('' if (own := str(value)[1:]).lower() in ('yes', 'on', 'true', '1') else f' ({own})')
                elif kind == '/Ch':
                    shown = {str(o[0]): o[1] for o in has('/Opt') or () if isinstance(o, list) and len(o) == 2}
                    value = ', '.join(str(shown.get(str(v), v)) for v in (value if isinstance(value, list) else [value] if value is not None else []))
                elif hasattr(value, 'get_data'): value = value.get_data().decode('utf-8', 'replace')
            else: continue
            line = ' '.join(str(name).split())[:200].rstrip(' :') + ': ' + (said := ' '.join(str(value or '').split()))
            if said and line not in out: out.append(line)
        except MemoryError: raise
        except Exception: continue   # one that makes no sense
    return '\n\nFilled in on this page:\n\n' + '\n\n'.join(out) if out else ''   # each a paragraph of its own


def pictured(page):
    """Whether a page holds a large picture, by the size that the file gives."""
    for x in ((page.get('/Resources') or {}).get('/XObject') or {}).values():
        x = x.get_object()
        if x.get('/Subtype') == '/Image' and int(x.get('/Width', 0)) * int(x.get('/Height', 0)) >= LARGE: return True
    return False


def pdf(raw, out, most, scans):
    """A page with text of its own is read as it stands. One without is read from its picture, and one with hardly any and a large picture both ways."""
    reader, seen, more = own(raw), Scans(raw, scans), False
    total = len(reader.pages) if reader else seen.open().count
    out.say(unit='Page', total=total)
    for n in range(1, min(total, most) + 1):
        text, form, large = '', '', True
        if reader:
            try:
                page = reader.pages[n - 1]
                text = (page.extract_text() or '').strip()
                large = pictured(page)
                form = filled(page)
            except MemoryError: raise
            except Exception: pass   # Windows may still show it
        if len(text) >= FEW or text + form and not large:
            more = more or large
            out.page(n, (text + form).strip())
            continue
        found, why = seen.read(n)
        both = text if flat(text) not in flat(found) else ''   # Windows draws the page's own text, too
        out.page(n, ('\n'.join(t for t in (both, found) if t) + form).strip(), seen=bool(found), missing=why if not text or not why else 'part' if why != 'empty' else '')
    return ['pictures'] if more else []


def flat(text): return ''.join(text.split()).lower()


def main(source, to):
    out = Out(to)
    inside = None
    if sys.platform == 'win32':
        import container
        inside = container.inside()
    out.say(inside=inside)
    x = json.loads(source.readline())
    raw = source.read(x['size'])
    if len(raw) != x['size']: return   # the service is gone
    ext = x['ext']
    try:
        if ext == '.pdf': notes = pdf(raw, out, x['pages'], x['scans'])
        elif ext in office.MAIN: notes = documents(raw, out, ext, x['pages'])
        elif x['kind'] == 'image': notes = picture(raw, out)
        else: notes = plain(raw, out)
        out.say(notes=notes, end=True)
    except (Refused, office.Bad) as e: out.say(refused=str(e))
    except ocr.Failed as e: out.say(refused=e.code, number=e.number)
    except (MemoryError, RecursionError): out.say(refused='large')


if __name__ == '__main__':
    main(sys.stdin.buffer, sys.stdout.buffer)
    os._exit(0)   # all is said; what Windows still holds goes with the program
