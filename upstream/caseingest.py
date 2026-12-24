"""Read an imported file into pages and paragraphs and add it to a legal case.

Runs under the app interpreter (pypdf, python-docx, PyObjC available). Unlike the
ordinary chat import, nothing is cut off at 18,000 characters: the whole document is
stored page by page so later analysis can retrieve any part of it.
"""
import re, runpy, time, types, zipfile
from pathlib import Path

cs = types.SimpleNamespace(**runpy.run_path(str(Path(__file__).with_name('casestore.py'))))
MAX_PAGES = 600
MAX_OCR_PAGES = 60
PATIENCE = 150   # seconds of text recognition in one document, after which no place is looked at a second time (the import ends after 420)
spent = [0.0]
MAX_UNPACKED = 150_000_000


def paragraphs(text, limit=1400):
    """Split raw text into paragraphs, breaking very long ones at sentence ends."""
    text = text.replace('\r', '')
    blocks = re.split(r'\n\s*\n', text) if re.search(r'\n\s*\n', text) else [text]
    result = []
    for block in blocks:
        block = ' '.join(line.strip() for line in block.split('\n') if line.strip())
        # Numbered paragraphs ("12. On the morning of ...") start a new passage.
        for piece in re.split(r'(?<=[.!?:;])\s+(?=\d{1,3}\.\s+[A-Z])', block):
            piece = piece.strip()
            while len(piece) > limit:
                cut = max(piece.rfind('. ', 0, limit), piece.rfind('? ', 0, limit), piece.rfind('! ', 0, limit))
                cut = cut + 1 if cut > limit // 3 else limit
                result.append(piece[:cut].strip())
                piece = piece[cut:].strip()
            if piece:
                result.append(piece)
    return result


_reader = []   # ocr.py, once for all pages: it remembers when macOS refuses, so that a long scan does not wait at every page


def _ocr_pdf_page(path, index):
    """The picture of the page stays in memory. A file with it would be left behind when this is ended half way."""
    import AppKit as A, Quartz as Q, objc
    if not _reader:
        _reader.append(runpy.run_path('ocr.py')['reading'])
    with objc.autorelease_pool():   # without it macOS keeps about 40 MB for each page until the program ends
        doc = Q.PDFDocument.alloc().initWithURL_(A.NSURL.fileURLWithPath_(str(path.absolute())))
        image = doc.pageAtIndex_(index).thumbnailOfSize_forBox_((1400, 1900), 0)
        rep = A.NSBitmapImageRep.imageRepWithData_(image.TIFFRepresentation())
        page = bytes(rep.representationUsingType_properties_(A.NSBitmapImageFileTypePNG, {}))
        began = time.monotonic()
        try:
            return _reader[0](page, max(0, PATIENCE - spent[0]))
        finally:
            spent[0] += time.monotonic() - began


def scanned(page, text):
    """A page to read from its picture: no text, or only a line such as a stamped number beside a picture."""
    if not text.strip():
        return True
    try:
        return len(text.strip()) < 60 and len(page.images) > 0
    except Exception:
        return False


def pdf_text(path, index, page, look=True):
    """(text of one page, how). `how` is '' for the page's own text, 'ocr' when recognised in its picture, and 'left'
    when that would have been needed but `look` is off. 'part' is added when parts of the picture could not be read, 'now' when macOS
    refused to read it: then nothing is known about what is missing."""
    text = page.extract_text() or ''
    if not scanned(page, text):
        return text, ''
    if not look:
        return text, 'left'
    try:
        seen, missing = _ocr_pdf_page(Path(path), index)
    except Exception:
        seen, missing = '', True
    more = ' now' if missing == 'now' else ' part' if missing else ''
    return (seen, 'ocr' + more) if len(seen.strip()) > len(text.strip()) else (text, more.strip())


def partly(pages):
    """The sentence about pages of which parts could not be read; casestore.py and knowledge.py find the pages in it again (`gaps`)."""
    return 'Parts of page%s %s could not be read' % ('s' * (len(pages) > 1), ', '.join(map(str, pages))) if pages else ''


IN_PICTURE = 'Parts of this picture could not be read'


# ---- Word, PowerPoint and Excel. The parts are read in memory and nothing in them is run.
GONE = {'del', 'moveFrom', 'Fallback', 'delText', 'instrText'}   # deleted text, second copies and field codes: not what a reader sees


def _tag(node):
    return node.tag.rsplit('}', 1)[-1] if isinstance(node.tag, str) else ''


def _run(node):
    """The text of one paragraph. Its pieces are joined as they stand: a word in two styles is one word."""
    kind = _tag(node)
    if kind in GONE:
        return ''
    if kind == 't':
        return node.text or ''
    return {'tab': '\t', 'br': '\n', 'cr': '\n'}.get(kind, '') + ''.join(map(_run, node)) + ('\n' if kind == 'p' else '')


def lines(node):
    """Paragraphs and table rows below `node`, in reading order. The cells of a row stay together."""
    out = []
    for child in node:
        kind = _tag(child)
        if kind == 'p':
            out += [t for t in _run(child).split('\n') if t.strip()]
        elif kind == 'tr':
            cells = [' '.join(' '.join(lines(c)).split()) for c in child if _tag(c) == 'tc']
            out += [' | '.join(c for c in cells if c)] if any(cells) else []
        elif kind not in GONE:
            out += lines(child)
    return out


def _parts(path):
    z = zipfile.ZipFile(path)
    if sum(i.file_size for i in z.infolist()) > MAX_UNPACKED:
        z.close()
        raise ValueError('archive too large')
    return z


def word(path):
    """The paragraphs and table rows of a Word file."""
    from defusedxml.ElementTree import fromstring
    with _parts(path) as z:
        return lines(fromstring(z.read('word/document.xml')))


def slides(path):
    """The text lines of each slide, in the order the slides are shown. A slide without text is an empty list, so
    that the number of a slide is the one PowerPoint shows."""
    from defusedxml.ElementTree import fromstring
    with _parts(path) as z:
        names = [n for n in z.namelist() if re.fullmatch(r'ppt/slides/slide\d+\.xml', n)]
        try:
            where = {r.get('Id'): 'ppt/' + r.get('Target').removeprefix('/ppt/') for r in fromstring(z.read('ppt/_rels/presentation.xml.rels'))}
            order = [where[next(v for k, v in s.items() if k.endswith('}id'))] for s in fromstring(z.read('ppt/presentation.xml')).iter() if _tag(s) == 'sldId']
        except (KeyError, StopIteration, AttributeError):
            order = []
        if not order or not set(order) <= set(names):
            order = sorted(names, key=lambda n: int(re.sub(r'\D', '', n)))
        return [lines(fromstring(z.read(n))) for n in order]


def sheets(path, limit=20000):
    """([(sheet name, rows as text)], whether rows were left out). A value stays in one line with its label."""
    from openpyxl import load_workbook
    _parts(path).close()
    book, out, count = load_workbook(path, read_only=True, data_only=True), [], 0
    try:
        for sheet in book.worksheets:
            rows = []
            out.append((sheet.title, rows))
            sheet.reset_dimensions()   # some programs write a wrong size of the sheet; then rows would be left out silently
            for row in sheet.iter_rows(values_only=True):
                cells = [str(c).removesuffix(' 00:00:00').strip() for c in row if c is not None and str(c).strip()]
                if cells and count >= limit:
                    return out, True
                if cells:
                    rows.append(' | '.join(cells))
                    count += 1
    finally:
        book.close()
    return out, False


def read_pages(path):
    """Return (pages, note). pages is a list of pages; each page is a list of paragraphs."""
    path = Path(path)
    ext = path.suffix.lower()
    notes = []
    spent[0] = 0.0
    if ext == '.pdf':
        from pypdf import PdfReader
        reader = PdfReader(path)
        total = len(reader.pages)
        if total > MAX_PAGES:
            notes.append(f'only the first {MAX_PAGES} of {total} pages were indexed')
        pages, looked, used, left, blank, part, now, some = [], 0, [], 0, 0, [], [], []
        for index, page in enumerate(reader.pages[:MAX_PAGES]):
            text, how = pdf_text(path, index, page, looked < MAX_OCR_PAGES)
            looked += 'ocr' in how or not text.strip()
            if 'ocr' in how:
                used.append(index + 1)
            if 'part' in how:
                part.append(index + 1)
            if 'now' in how:
                (some if text.strip() else now).append(index + 1)
            left += how == 'left'
            blank += how not in ('left', 'now') and not text.strip()
            pages.append(paragraphs(text))
        if used:
            notes.append('text recognition (OCR) was used on ' + cs.spans(used))   # casestore.py finds the pages in it again (`pictured`)
        if left:
            notes.append(f'{left} page(s) that are pictures were not read, because text recognition stops after {MAX_OCR_PAGES} pages')
        if part:
            notes.append(partly(part))
        notes += [cs.refused(p, p is some) for p in (now, some) if p]
        if blank:
            notes.append(f'{blank} page(s) have no readable text')
        return pages, '; '.join(notes)
    if ext == '.docx':
        return [[q for item in word(path) for q in paragraphs(item)]], 'Word files have no fixed pages; all text is page 1'
    if ext in ('.txt', '.md', '.csv'):
        raw = path.read_bytes()
        try:
            text = raw.decode('utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8-sig')
        except UnicodeDecodeError:
            text = raw.decode('latin-1')
            notes.append('file was not UTF-8; read as Latin-1')
        if ext == '.csv':   # one passage per row, so that a value stays in one line with its label
            return [[q for row in text.splitlines() if row.strip() for q in paragraphs(row)]], '; '.join(notes)
        return [paragraphs(text)], '; '.join(notes)
    if ext in ('.png', '.jpg', '.jpeg', '.webp'):
        try:
            text, missing = runpy.run_path('ocr.py')['reading'](path)
        except Exception:
            text, missing = '', True
        found = 'image; only text recognised by OCR is searchable' if text.strip() else 'image' if missing else 'image with no recognisable text'
        return [paragraphs(text)], found + ('; ' + (cs.refused(parts=bool(text.strip())) if missing == 'now' else IN_PICTURE) if missing else '')
    if ext == '.pptx':
        pages = [[q for item in slide for q in paragraphs(item)] for slide in slides(path)]
        empty = sum(not p for p in pages)
        return pages, 'each slide is a page' + (f'; {empty} slide(s) have no text' if empty else '')
    if ext == '.xlsx':
        found, cut = sheets(path)
        return [rows for _, rows in found], 'each sheet is a page' + ('; only the first 20,000 rows were read' if cut else '')
    return [[]], 'stored as an original only; this file type is not text-indexed yet'


RETRY = ' ' + cs.AGAIN + ' The original is kept. Import the same file again in a few minutes, and it is read again.'


def ingest(case_name, path, display_name):
    """Add one file to the named case. Returns a short line for the conversation."""
    path = Path(path)
    pages, note = read_pages(path)
    db = cs.connect()
    try:
        cid = cs.case_id(db, case_name)
        old = db.execute('select * from documents where case_id=? and sha256=?', (cid, cs.sha256_file(path))).fetchone()
        gone = cs.state(old) if old else ''
        waits = cs.later(old['note']) if old else []
        row, new = cs.add_document(db, cid, path, display_name or path.name, pages, note)
        again = bool(waits) and cs.read_again(db, row, pages, note)
        row = db.execute('select * from documents where id=?', (row['id'],)).fetchone()
        count = db.execute('select count(*) from passages where doc_id=?', (row['id'],)).fetchone()[0]
    finally:
        db.close()
    if again:
        return (f'{row["label"]} in case “{case_name}” was read again: {count} passage(s).' + (' Note: ' + row['note'] + '.' if row['note'] else '')
                + (RETRY if cs.later(row['note']) else ''))
    if waits:
        return f'macOS still could not read all of {row["label"]} in case “{case_name}”. What was there stays as it was.' + RETRY
    if gone:
        return f'The original of {row["label"]} in case “{case_name}” was {gone}. It has been put back from this identical file.'
    if not new:
        return f'Already in case “{case_name}” as {row["label"]} (identical file, SHA-256 {row["sha256"][:16]}…). Nothing was added.'
    line = (f'Added to case “{case_name}” as {row["label"]} · {row["pages"]} page(s), {count} passage(s) · '
            f'filed as: {row["category"]} · SHA-256 {row["sha256"][:16]}… · original kept read-only. That kind is a guess. Press “Documents” below the message box to change it, or to remove the document.')
    if row['note']:
        line += ' Note: ' + row['note'] + '.' + (' ' + cs.CAREFUL if cs.pictured(row['note'], row['pages']) else '')
    return line + (RETRY if cs.later(row['note']) else '') + ' Importing a document does not authenticate it.'
