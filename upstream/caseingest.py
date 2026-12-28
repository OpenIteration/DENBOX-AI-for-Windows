"""Read an imported file into pages and paragraphs and add it to a legal case.

Runs under the app interpreter (pypdf, python-docx, PyObjC available). Unlike the
ordinary chat import, nothing is cut off at 18,000 characters: the whole document is
stored page by page so later analysis can retrieve any part of it.
"""
import bisect, re, runpy, time, types, zipfile
from pathlib import Path

cs = types.SimpleNamespace(**runpy.run_path(str(Path(__file__).with_name('casestore.py'))))
MAX_PAGES = 600
MAX_OCR_PAGES = 60
PATIENCE = 150   # seconds of text recognition in one document, after which no place is looked at a second time (the import ends after 420)
spent = [0.0]
MAX_UNPACKED = 150_000_000


def sentence_end(text, limit):
    """Where the last sentence that ends within `limit` characters ends, as casestore.sentences() sees sentences: not behind an
    abbreviation such as "Mr.", and not inside a quotation or the name of a law. 0 when none ends there."""
    # enough to see where a quotation closes; a whole book at each cut would take too long. Character for character, so places stay
    same = text[:2 * limit].translate({0x2018: "'", 0x2019: "'", 0x201c: '"', 0x201d: '"'})
    inside = [(a, b) for a, b, _ in cs.quotations(same) + cs.laws(same)]
    end = 0
    for m in re.finditer(r'[.!?\u2026]["\')\]]*\s+(?=["\'(\[]*[^\Wa-z_])|[\u3002\uff01\uff1f][\u300d\u300f"\')\]]*\s*', same[:limit + 1]):
        if m.end() <= limit and not cs._SHORT.search(same[max(0, m.start() - 40):m.start() + 1]) and not any(a <= m.start() and m.end() <= b for a, b in inside):
            end = m.end()
    return end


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
                cut = sentence_end(piece, limit)
                cut = cut if cut > limit // 3 else limit
                result.append(piece[:cut].strip())
                piece = piece[cut:].strip()
            if piece:
                result.append(piece)
    return result


_reader = []   # ocr.py, once for all pages: it remembers when macOS refuses, so that a long scan does not wait at every page


def page_picture(path, index, size=(1400, 1900)):
    """One page of a PDF as a PNG that fits into `size`, in memory only. ValueError when the file has no such page."""
    import AppKit as A, Quartz as Q, objc
    with objc.autorelease_pool():   # without it macOS keeps about 40 MB for each page until the program ends
        doc = Q.PDFDocument.alloc().initWithURL_(A.NSURL.fileURLWithPath_(str(path.absolute())))
        if doc is None or not 0 <= index < doc.pageCount(): raise ValueError('There is no such page.')
        image = doc.pageAtIndex_(index).thumbnailOfSize_forBox_(size, 0)
        rep = A.NSBitmapImageRep.imageRepWithData_(image.TIFFRepresentation())
        return bytes(rep.representationUsingType_properties_(A.NSBitmapImageFileTypePNG, {}))


def _ocr_pdf_page(path, index):
    """The picture of the page stays in memory. A file with it would be left behind when this is ended half way."""
    import objc
    if not _reader:
        _reader.append(runpy.run_path('ocr.py')['reading'])
    with objc.autorelease_pool():
        page = page_picture(path, index)
        began = time.monotonic()
        try:
            return _reader[0](page, max(0, PATIENCE - spent[0]))
        finally:
            spent[0] += time.monotonic() - began


STAMPED = 600   # characters: a page with a picture over most of it and less text of its own than this may be a scan with a filing stamp or a header


def picture_share(page):
    """The part of the page that its largest picture covers, from where the page draws it; 0 when that cannot be told."""
    from pypdf.generic import ContentStream
    largest = [0.0]

    def walk(operations, resources, ctm, depth):
        saved, drawn = [], (resources.get('/XObject') or {}) if resources else {}
        for operands, operator in operations:
            if operator == b'q':
                saved.append(ctm)
            elif operator == b'Q' and saved:
                ctm = saved.pop()
            elif operator == b'cm':
                a, b, c, d = (float(x) for x in operands[:4])
                ctm = (a * ctm[0] + b * ctm[2], a * ctm[1] + b * ctm[3], c * ctm[0] + d * ctm[2], c * ctm[1] + d * ctm[3])
            elif operator == b'INLINE IMAGE':
                largest[0] = max(largest[0], abs(ctm[0] * ctm[3] - ctm[1] * ctm[2]))
            elif operator == b'Do' and operands[0] in drawn:
                what = drawn[operands[0]].get_object()
                if what.get('/Subtype') == '/Image':
                    largest[0] = max(largest[0], abs(ctm[0] * ctm[3] - ctm[1] * ctm[2]))
                elif what.get('/Subtype') == '/Form' and depth < 3:
                    a, b, c, d = (float(x) for x in (what.get('/Matrix') or (1, 0, 0, 1))[:4])
                    walk(ContentStream(what, page.pdf).operations, what.get('/Resources') or resources,
                         (a * ctm[0] + b * ctm[2], a * ctm[1] + b * ctm[3], c * ctm[0] + d * ctm[2], c * ctm[1] + d * ctm[3]), depth + 1)
    try:
        walk(page.get_contents().operations, page.get('/Resources'), (1.0, 0.0, 0.0, 1.0), 0)
        return largest[0] / abs(float(page.mediabox.width) * float(page.mediabox.height))
    except Exception:
        return 0


def shows_something(page):
    """Whether a picture on the page is more than one plain surface, as the scan of an empty page is. Made small first, so that specks of dust do not count."""
    try:
        for picture in page.images:
            small = picture.image.convert('L')
            small.thumbnail((64, 64))
            low, high = small.getextrema()
            if high - low > 24:
                return True
        return False
    except Exception:   # it cannot be looked at, so nobody read it
        return True


def scanned(page, text):
    """A page to read from its picture: no text, only a line such as a stamped number beside a picture, or a little text on a page that is mostly picture."""
    if not text.strip():
        return True
    try:
        if len(text.strip()) < 60:
            return len(page.images) > 0
        return len(text.strip()) < STAMPED and picture_share(page) >= 0.5
    except Exception:
        return False


def filled(page):
    """What was typed or ticked on a page of a PDF form, and boxes of text laid over it. extract_text() sees none of it."""
    out = {}
    try:
        notes = page.get('/Annots') or []
        notes = notes.get_object() if hasattr(notes, 'get_object') else notes
    except Exception:
        return []
    for k, ref in enumerate(notes):
        try:
            note = ref.get_object()
            if note.get('/Subtype') == '/FreeText':
                if said := ' '.join(str(note.get('/Contents') or '').split()):
                    out[('text', k)] = said
                continue
            if note.get('/Subtype') != '/Widget':
                continue
            names, label, kind, value, flags, node = [], '', None, None, None, note
            for _ in range(16):   # a field may keep its name, kind and value in the fields above it
                if node.get('/T') is not None:
                    names.insert(0, str(node['/T']))
                label = label or str(node.get('/TU') or '')
                kind = kind or node.get('/FT')
                value = node.get('/V') if value is None else value
                flags = node.get('/Ff') if flags is None else flags
                if node.get('/Parent') is None:
                    break
                node = node['/Parent'].get_object()
            name = ' '.join((label or '.'.join(names)).split()) or 'field'
            if kind == '/Btn':
                if int(flags or 0) & 65536:   # a push button holds nothing
                    continue
                on = str(value if value is not None else note.get('/AS') or '/Off').lstrip('/')
                said = 'not ticked' if on == 'Off' else 'ticked' if on in ('Yes', 'On') else 'chosen: ' + on
            elif kind == '/Tx' and int(flags or 0) & 8192:   # a password field
                continue
            elif kind == '/Sig':   # its value is the signature itself, pages of bytes: only that it is there, and the name in it
                if value is None:
                    continue
                signer = ' '.join(str(value.get_object().get('/Name') or '').split())
                said = 'has an electronic signature' + (' in the name of ' + signer if signer else '')
            else:
                value = value.get_object() if hasattr(value, 'get_object') else value
                said = ', '.join(map(str, value)) if isinstance(value, list) else str(value or '')
                said = ' '.join(said.split())
            if said:
                out[('.'.join(names) or k,)] = f'{name}: {said}'
        except Exception:
            continue
    return list(out.values())


def pdf_text(path, index, page, look=True):
    """(text of one page, how). `how` is '' for the page's own text, 'ocr' when recognised in its picture, and 'left'
    when that would have been needed but `look` is off. 'part' is added when parts of the picture could not be read, 'now' when macOS
    refused to read it: then nothing is known about what is missing. 'looked' is a picture that was read and gave no more than the page's own
    text; it counts against the limit like any other. What is filled in on a form is added to the text."""
    text = (page.extract_text() or '').encode('utf-8', 'replace').decode('utf-8')   # a broken character table can give half characters, which nothing can store
    said = '; '.join(filled(page)).encode('utf-8', 'replace').decode('utf-8')
    form = lambda t: (t + '\n\n' if t.strip() else '') + 'Filled in on this page: ' + said if said else t
    if not scanned(page, text):
        return form(text), ''
    if not look:
        return form(text), 'left'
    try:
        seen, missing = _ocr_pdf_page(Path(path), index)
    except Exception:
        seen, missing = '', True
    more = ' now' if missing == 'now' else ' part' if missing else ''
    if len(seen.strip()) <= len(text.strip()):
        return form(text), 'looked' + more
    if len(text.strip()) >= 60 and ' '.join(text.split()) not in ' '.join(seen.split()):
        seen = text + '\n\n' + seen   # a little text of its own beside the picture: both are kept
    return form(seen), 'ocr' + more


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
    if kind == 'checkBox':   # a box of a form: it has no text of its own
        state = next((c for name in ('checked', 'default') for c in node if _tag(c) == name), None)
        return _ticked(state is not None and _attr(state, 'val') not in ('0', 'false', 'off'))
    if kind == 'ddList':   # a list to choose from in a form: the entry that was chosen
        entries = [_attr(c, 'val') or '' for c in node if _tag(c) == 'listEntry']
        chosen = next((_attr(c, 'val') for name in ('result', 'default') for c in node if _tag(c) == name), '0')
        return entries[int(chosen)] if str(chosen).isdigit() and int(chosen) < len(entries) else ''
    if kind == 'sym':   # a sign from a symbol font, among them the usual boxes and marks of a form
        try:
            code = int(_attr(node, 'char') or '', 16)
        except ValueError:
            return ''
        font = (_attr(node, 'font') or '').lower()
        return SIGNS.get((font, code & 0xff) if font.startswith('wingdings') else ('', code), '')
    return {'tab': '\t', 'br': '\n', 'cr': '\n', 'noBreakHyphen': '-'}.get(kind, '') + ''.join(map(_run, node)) + ('\n' if kind == 'p' else '')


def _ticked(on):
    return '[ticked]' if on else '[not ticked]'


SIGNS = {**{('wingdings', c): _ticked(False) for c in (0x6f, 0x71, 0xa8)}, **{('wingdings', c): _ticked(True) for c in (0xfd, 0xfe)}, ('wingdings', 0xfb): '\u2717', ('wingdings', 0xfc): '\u2713',
         ('wingdings 2', 0xa3): _ticked(False), **{('wingdings 2', c): _ticked(True) for c in (0x51, 0x52, 0x53, 0x54)}, ('wingdings 2', 0x4f): '\u2717', ('wingdings 2', 0x50): '\u2713',
         ('', 0x2610): _ticked(False), ('', 0x2611): _ticked(True), ('', 0x2612): _ticked(True), ('', 0x2713): '\u2713', ('', 0x2714): '\u2713', ('', 0x2717): '\u2717', ('', 0x2718): '\u2717'}


def _cells(row):
    """The cells of a table row, also those that a content control of a form wraps."""
    for c in row:
        if _tag(c) == 'tc':
            yield c
        elif _tag(c) in ('sdt', 'sdtContent', 'customXml', 'smartTag', 'ins', 'moveTo'):
            yield from _cells(c)


def _attr(node, name):
    return next((v for k, v in node.attrib.items() if k.rsplit('}', 1)[-1] == name), None)


def _child(node, *names):
    for name in names:
        node = None if node is None else next((c for c in node if _tag(c) == name), None)
    return node


def _span(cell):
    """How many columns a cell of a Word table takes."""
    span = _child(cell, 'tcPr', 'gridSpan')
    try:
        return max(1, int(_attr(span, 'val'))) if span is not None else 1
    except (TypeError, ValueError):
        return 1


def lines(node, mark=lambda p: ''):
    """Paragraphs and table rows below `node`, in reading order. The cells of a row stay together, and an empty cell keeps
    its place, so that a value stays under its heading. `mark` gives what stands before a paragraph, such as a list number."""
    out = []
    for child in node:
        kind = _tag(child)
        if kind == 'p':
            text = [t for t in _run(child).split('\n') if t.strip()]
            if text and (before := mark(child)):
                text[0] = before + ' ' + text[0]
            out += text
        elif kind == 'tr':
            before = _child(child, 'trPr', 'gridBefore')
            cells = [''] * (int(_attr(before, 'val') or 0) if before is not None else 0)
            for c in _cells(child):
                cells += [' '.join(' '.join(lines(c, mark)).split())] + [''] * (_span(c) - 1)
            while cells and not cells[-1]:
                cells.pop()
            out += [' | '.join(cells)] if cells else []
        elif kind not in GONE:
            out += lines(child, mark)
    return out


def _numbered(number, form):
    if form in ('lowerLetter', 'upperLetter'):
        said = chr(97 + (number - 1) % 26) * ((number - 1) // 26 + 1)
    elif form in ('lowerRoman', 'upperRoman'):
        said, left = '', number
        for value, sign in ((1000, 'm'), (900, 'cm'), (500, 'd'), (400, 'cd'), (100, 'c'), (90, 'xc'), (50, 'l'), (40, 'xl'), (10, 'x'), (9, 'ix'), (5, 'v'), (4, 'iv'), (1, 'i')):
            said, left = said + sign * (left // value), left % value
    else:
        return str(number)
    return said.upper() if form.startswith('upper') else said


def _numbering(read):
    """A function that gives each paragraph of a Word file the number its list shows, in reading order."""
    numbering, styles = read('word/numbering.xml'), read('word/styles.xml')
    if numbering is None:
        return lambda p: ''
    value = lambda node, *names: None if (found := _child(node, *names)) is None else _attr(found, 'val')
    abstract, nums, styled, counts, restart = {}, {}, {}, {}, {}
    for node in numbering:
        if _tag(node) == 'abstractNum':
            abstract[_attr(node, 'abstractNumId')] = {int(_attr(l, 'ilvl')): (int(value(l, 'start') or 1), value(l, 'numFmt') or 'decimal', value(l, 'lvlText') or '') for l in node if _tag(l) == 'lvl'}
        elif _tag(node) == 'num':
            nums[_attr(node, 'numId')] = value(node, 'abstractNumId')
            for over in node:   # a list that begins again, although it looks like the one before
                if _tag(over) == 'lvlOverride' and value(over, 'startOverride') is not None:
                    restart[_attr(node, 'numId'), int(_attr(over, 'ilvl') or 0)] = int(value(over, 'startOverride'))
    for node in styles if styles is not None else []:
        if _tag(node) == 'style' and value(node, 'pPr', 'numPr', 'numId'):
            styled[_attr(node, 'styleId')] = (value(node, 'pPr', 'numPr', 'numId'), int(value(node, 'pPr', 'numPr', 'ilvl') or 0))

    def mark(p):
        style = styled.get(value(p, 'pPr', 'pStyle'), (None, 0))
        num = value(p, 'pPr', 'numPr', 'numId') or style[0]
        level = int(value(p, 'pPr', 'numPr', 'ilvl') or style[1])
        levels = abstract.get(nums.get(num))
        if not levels or level not in levels:
            return ''
        count = counts.setdefault(nums[num], {})
        if (num, level) in restart:
            count[level] = restart.pop((num, level)) - 1
        count[level] = count.get(level, levels[level][0] - 1) + 1
        for deeper in [k for k in count if k > level]:
            del count[deeper]
        form, text = levels[level][1], levels[level][2]
        if form == 'bullet':
            return '-'
        if form == 'none':
            return ''
        return re.sub(r'%([1-9])', lambda m: _numbered(count.get(int(m[1]) - 1, levels.get(int(m[1]) - 1, (1,))[0]), levels.get(int(m[1]) - 1, (1, form))[1]), text)
    return mark


def _parts(path):
    z = zipfile.ZipFile(path)
    if sum(i.file_size for i in z.infolist()) > MAX_UNPACKED:
        z.close()
        raise ValueError('archive too large')
    return z


def word(path):
    """The paragraphs and table rows of a Word file, with their list numbers, then its headers, footers, footnotes and endnotes."""
    from defusedxml.ElementTree import fromstring
    with _parts(path) as z:
        read = lambda name: fromstring(z.read(name)) if name in z.namelist() else None
        document, mark = fromstring(z.read('word/document.xml')), _numbering(read)
        called = {}   # (kind, its number inside the file) -> the number a reader sees
        for node in document.iter():
            if _tag(node) in ('footnoteReference', 'endnoteReference'):
                kind = _tag(node).removesuffix('Reference')
                called.setdefault((kind, _attr(node, 'id')), 1 + sum(k == kind for k, _ in called))
        def refs(p):
            found = [f'[{_tag(n).removesuffix("Reference")} {called[(_tag(n).removesuffix("Reference"), _attr(n, "id"))]}]' for n in p.iter() if _tag(n) in ('footnoteReference', 'endnoteReference')]
            return ' '.join(found)
        out = []
        for child in document.iter():
            if _tag(child) == 'body':
                for block in child:
                    holder = [block]
                    said = lines(holder, mark)
                    if said and (r := refs(block)):
                        said[-1] += ' ' + r
                    out += said
        seen = set()
        for part, label in (('header', 'Header'), ('footer', 'Footer')):
            for name in sorted(n for n in z.namelist() if re.fullmatch(rf'word/{part}\d*\.xml', n)):
                said = ' '.join(' '.join(lines(fromstring(z.read(name)))).split())
                if said and not said.isdigit() and (label, said) not in seen:
                    seen.add((label, said))
                    out.append(f'{label}: {said}')
        for kind in ('footnote', 'endnote'):
            notes = read(f'word/{kind}s.xml')
            for note in notes if notes is not None else []:
                if _attr(note, 'type') in (None, 'normal') and (said := ' '.join(' '.join(lines(note)).split())):
                    out.append(f'{kind.capitalize()} {called.get((kind, _attr(note, "id")), "(not referred to)")}: {said}')
        return out


def not_read(path):
    """What an Office file holds that the readers above leave out, as a sentence for the note, or ''."""
    with _parts(path) as z:
        names = z.namelist()
    found = [what for what, where in (('comments', r'(word|ppt|xl)/comments?[^/]*\.xml|ppt/comments/.*'), ('charts', r'(word|ppt|xl)/charts/chart\d+\.xml'),
                                      ('SmartArt', r'(word|ppt|xl)/diagrams/data\d*\.xml')) if any(re.fullmatch(where, n) for n in names)]
    said = ['the text of %s was not read' % ' and '.join([', '.join(found[:-1])] * (len(found) > 1) + found[-1:])] if found else []
    if pictures := sum(bool(re.fullmatch(r'(word|ppt|xl)/media/[^/]+\.(png|jpe?g|gif|bmp|tiff?|emf|wmf|webp|heic)', n, re.I)) for n in names):
        said.append('%d picture(s) were not read' % pictures)
    return '; '.join(said)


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

        def notes(slide):
            """What the speaker wrote for this slide: the text box of its notes page, without the slide number beside it."""
            links = 'ppt/slides/_rels/' + slide.rsplit('/', 1)[1] + '.rels'
            for link in fromstring(z.read(links)) if links in z.namelist() else []:
                page = 'ppt/' + link.get('Target', '').removeprefix('../').removeprefix('/ppt/')
                if link.get('Type', '').endswith('/notesSlide') and page in z.namelist():
                    said = []
                    for shape in fromstring(z.read(page)).iter():
                        if _tag(shape) == 'sp' and any(_tag(n) == 'ph' and _attr(n, 'type') == 'body' for n in shape.iter()):
                            said += lines(shape)
                    return ['Speaker notes: ' + ' '.join(said)] if said else []
            return []
        return [lines(fromstring(z.read(n))) + notes(n) for n in order]


def sheets(path, limit=20000):
    """([(sheet name, rows as text)], whether rows were left out). A value stays in one line with its label."""
    from openpyxl import load_workbook
    _parts(path).close()
    book, out, count = load_workbook(path, read_only=True, data_only=True), [], 0
    written = load_workbook(path, read_only=True)   # the same cells with their formulas, for those that were saved without a result

    def shown(cell, formula):
        value = cell.value
        if value is None:
            return f'[formula {formula}, result not saved]' if isinstance(formula, str) and formula.startswith('=') else ''
        # A percent sign in quotes or behind a backslash is only shown, and the number is not a hundredth.
        if type(value) in (int, float) and '%' in re.sub(r'"[^"]*"|\\.|\[[^\]]*\]', '', getattr(cell, 'number_format', '') or ''):
            return f'{value * 100:.10g}%'
        return str(value).removesuffix(' 00:00:00').strip()
    try:
        for sheet, formulas in zip(book.worksheets, written.worksheets):
            rows = []
            out.append((sheet.title, rows))
            sheet.reset_dimensions()   # some programs write a wrong size of the sheet; then rows would be left out silently
            formulas.reset_dimensions()
            for row, under in zip(sheet.iter_rows(), formulas.iter_rows(values_only=True)):
                cells = [shown(c, under[k] if k < len(under) else None) for k, c in enumerate(row)]
                while cells and not cells[-1]:   # an empty cell in the middle keeps its place: a value stays under its heading
                    cells.pop()
                if cells and count >= limit:
                    return out, True
                if cells:
                    rows.append(' | '.join(cells))
                    count += 1
    finally:
        book.close()
        written.close()
    return out, False


class Unknown(ValueError):
    """A text file whose letters cannot be told. `plain` is for the owner."""
    plain = 'This text file is not UTF-8, and how its letters are written could not be told. Save it as UTF-8 text and add it again.'


# The letters that stand most often in a script, by which a character table is told from another one that also fits the bytes.
_COMMON = dict(cyrillic=set('оеаинтсрвлкмдпуяы'), greek=set('αοιετσνηυρπκμλςάίόέή'), hebrew=set('יוהלאתרבשמםנ'), arabic=set('اليمنرتبةدعسوفقكهجشحأإ'), thai=set('านรอกเงมยลวดทสตะ่้ีิัชขคหพบจไุู็์ผ'))
_TABLES = (('cp1251', 'Windows-1251', 'cyrillic'), ('koi8_r', 'KOI8-R', 'cyrillic'), ('cp866', 'DOS Cyrillic', 'cyrillic'), ('cp1253', 'Windows-1253', 'greek'),
           ('cp1255', 'Windows-1255', 'hebrew'), ('cp1256', 'Windows-1256', 'arabic'), ('cp874', 'Windows-874', 'thai'))


def _asian(raw):
    """[(how well it fits, table, name)] for the tables that write a letter with two bytes. Pure guesswork is left out: a table counts by its everyday signs only."""
    out = []
    for table, name in (('cp932', 'Shift-JIS'), ('euc_jp', 'EUC-JP'), ('gb18030', 'GB18030'), ('big5', 'Big5'), ('cp949', 'Korean (CP949)')):
        try: text = raw.decode(table)
        except UnicodeDecodeError: continue
        far = [c for c in text if ord(c) > 127]
        kana, hangul, signs = (sum(bool(re.match(k, c)) for c in far) for k in ('[\u3040-\u30ff]', '[\uac00-\ud7a3]', '[\u4e00-\u9fff]'))
        marks = sum(c in '，。、：；？！（）「」『』《》“”‘’・ー…　％' for c in far)
        def usual(c, first, last):   # the everyday signs come first in the table
            b = c.encode(table); return len(b) == 2 and first <= b[0] <= last
        if 'JI' in name or 'JP' in name: fit = (kana + signs + marks) / len(far) if kana * 5 >= len(far) else 0
        elif hangul: fit = (sum(usual(c, 0xb0, 0xc8) and c >= '\uac00' for c in far) + marks) / len(far) if table == 'cp949' else 0
        else: fit = (sum(usual(c, *((0xb0, 0xd7) if table == 'gb18030' else (0xa4, 0xc6))) and '\u4e00' <= c <= '\u9fff' for c in far) + marks) / len(far) if table in ('gb18030', 'big5') else 0
        if table == 'cp949' and fit > .97 and hangul > 7: fit += .1   # everyday Korean also fits the Chinese table; Chinese of some length never fits this one
        out.append((fit, table, name))
    return out


DAMAGED = 'damaged UTF-8'


def told(table):
    """What is said of a text file that was no clean UTF-8, by what older() gave for it."""
    return 'some signs of this file are damaged and could not be read; \ufffd stands in their place' if table == DAMAGED else f'file was not UTF-8; read as {table}. Check accented letters and symbols'


def _damaged(raw):
    """The text of a UTF-8 file in which a few bytes are damaged, or whose last letter was cut off, with \ufffd in the place of each, or ''. A letter of UTF-8 is two to four bytes that fit
    each other, which text in an older table has by chance only: they have to be many more than the places that do not fit. Three bytes that fit say more than two."""
    fit = [len(m) for m in re.findall(rb'[\xc2-\xdf][\x80-\xbf]|[\xe0-\xef][\x80-\xbf]{2}|[\xf0-\xf4][\x80-\xbf]{3}', raw)]
    try: raw.decode('utf-8-sig'); return ''
    except UnicodeDecodeError as e: cut = e.reason == 'unexpected end of data' and len(raw) - e.start < 4
    text = raw.decode('utf-8-sig', 'replace'); bad = text.count('\ufffd') - raw.count(b'\xef\xbf\xbd')
    return text if fit and (cut or sum({2: 1, 3: 4, 4: 8}[n] for n in fit) >= 4 * bad) else ''


def _latin(west):
    """The table of a neighbouring language, from what its letters look like in Windows-1252: '¿' for ż and '³' for ł in the middle of words, 'ø', 'ì' and 'è' together for Czech ř, ě and č,
    'õ' beside 'ö' and 'á' for Hungarian ő, 'þ', 'ý' and 'ð' without the vowels of Icelandic for Turkish ş, ı and ğ. What a western language writes too is no sign of another one:
    'ì', 'ù' and 'è' at the end of Italian words, '¿' before a Spanish question, 'm³' and a figure with '³', and the 'þ' and 'ð' of Icelandic."""
    has = set(west.lower())
    # Slovak and Czech: č, ď, ň, š, ž, ľ and ť, of which ľ ('¾') and ť (a byte that Windows-1252 does not have) never stand behind a letter in a western text. Their ô is one of French too
    odd = {c for c in 'šžïò' if c in has} | ({'è'} if re.search(r'è(?=[^\W\d_])', west.lower()) else set()); after = len(set(re.findall('(?<=[^\\W\\d_])[¾\ufffd]', west)))
    if has & set('áíýú') and not has & set('ãàâêñûùœæ') and (after and (odd or has & set('áíýúô')) or len(odd) > 2 or odd & set('šž') and odd - set('šž')) and not (after and has & set('ç')): return 'cp1250'
    if len(has & set('ìøùèïò')) > 2 and has & set('áíý') and not has & set('åæàâêô') and (re.search(r'[øì](?=[^\W\d_])', west.lower()) or has & set('šž') and re.search(r'è(?=[^\W\d_])', west.lower())): return 'cp1250'
    polish = re.sub(r'(?i)(?<![^\W\d_])[cdkm]?m³|\d[¹³¼]|(?<![^\W\d_³¹])¿', ' ', west)
    if len(re.findall(r'[³¹¿¶¼\x9c\x9f](?=[a-zê³¹¿])', polish)) + len(re.findall(r'(?<=[a-z])[¿¹³ê](?=[a-z])', polish)) > 1 and has & set('³¹¿') and not has & set('áíúàèâîôûäß'): return 'cp1250'
    if has & set('õû') and has & set('áé') and has & set('öü') and not has & set('ãçàêôîèâñ'): return 'cp1250'
    if has & set('þýð') and has & set('çöüþ') and not has & set('áéíóúæ') and (has & set('çü') or re.search(r'þ(?!\w)', west)) and not re.search(r'(?i)\b(?:að|og|það|þú|við|með|því)\b', west): return 'cp1254'
    return ''


def older(raw):
    """(text, name of the character table) for a text file that is not Unicode. Raises Unknown when no table fits clearly: gibberish must not pass for the file.
    In Latin writing a letter beyond ASCII stands alone among others; in other scripts they stand in rows."""
    if text := _damaged(raw): return text, DAMAGED
    part = raw if len(raw) <= 200000 else raw[:raw.rfind(b'\n', 0, 200000) + 1 or 200000]   # enough to tell by
    far = re.findall(rb'[\x80-\xff]+', part); high = sum(map(len, far))
    if sum(len(r) for r in far if len(set(r)) > 2) * 2 > high:   # a line of dashes is no writing
        found = []
        for table, name, script in _TABLES:
            try: text = part.decode(table)
            except UnicodeDecodeError: continue
            letters = [c for c in text if ord(c) > 127 and not c.isspace()]
            if not letters: continue
            fit = sum(c.lower() in _COMMON[script] for c in letters) / len(letters)
            turned = len(re.findall(r'(?<=[^\W\d_a-zA-Z])[^\W\d_a-zA-Z]', text)); wrong = sum(a.islower() and b.isupper() for a, b in zip(text, text[1:]))
            found.append((fit - wrong / max(1, turned) - .15 * (text.isupper() and script == 'cyrillic'), table, name))
        found += _asian(part)
        found.sort(key=lambda f: -f[0])
        if found and found[0][0] >= .7 and (len(found) < 2 or found[0][0] - found[1][0] >= .08):
            try: return raw.decode(found[0][1]), found[0][2]
            except UnicodeDecodeError: pass
        if high * 30 > len(part): raise Unknown(Unknown.plain)   # else a few odd signs in a text that can be read
    if table := _latin(raw.decode('cp1252', 'replace')):
        try: return raw.decode(table), 'Windows-' + table[2:]
        except UnicodeDecodeError: pass
    letter = rb'(?:(?<=[A-Za-z])%s|%s(?=[a-z]))'
    mac, windows = (len(re.findall(letter % (some, some), raw)) for some in (rb'[\x87\x88\x8a\x8e\x8f\x9a\x9f]', rb'[\xc0-\xd6\xd8-\xf6\xf8-\xff]'))
    inside = len(re.findall(rb'(?<=[a-z])[\xe0-\xf4\xf6-\xfe](?=[a-z])', raw))   # accents and capitals in Mac Roman, which do not stand between small letters
    if west := mac <= windows or inside * 3 >= mac:
        try:
            return raw.decode('cp1252'), 'Windows-1252'
        except UnicodeDecodeError:
            pass
        if west and re.search(rb'(?<=[A-Za-z\xc0-\xff])[\x8d\x8f\x9d]', raw):   # Ť, Ź and ť: no letters of Mac Roman when most others are those of Windows
            try: return raw.decode('cp1250'), 'Windows-1250'
            except UnicodeDecodeError: pass
    try:
        return raw.decode('mac_roman'), 'Mac Roman'
    except UnicodeDecodeError:
        return raw.decode('latin-1'), 'Latin-1'


def decoded(path):
    """(text of a plain file, the older table of letters it had to be read with, or '')"""
    raw = path.read_bytes()
    try: return raw.decode('utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8-sig'), ''
    except UnicodeDecodeError: return older(raw) if raw[:2] not in (b'\xff\xfe', b'\xfe\xff') else (raw.decode('utf-16', 'replace'), 'damaged UTF-16')


def starts(path, pieces):
    """Where in a file without pages each of these pieces begins: the line of a text, Markdown or CSV file, the paragraph or table row of a Word file, counted
    from 1. pieces: all the text read_pages() gave, in order, cut anywhere. Only spaces and line ends differ from the file, so the other characters are counted.
    None for other kinds of files, and when the pieces are not the whole text."""
    path, ext = Path(path), Path(path).suffix.lower()
    if ext == '.docx': units = word(path)
    elif ext in ('.txt', '.md', '.csv'): units = re.split(r'\r\n|\n|\r', decoded(path)[0])
    else: return None
    solid, ends, at, out = lambda s: len(''.join(s.split())), [], 0, []
    for u in units: at += solid(u); ends.append(at)
    whole, at = at, 0
    for p in pieces: out.append(bisect.bisect_right(ends, at) + 1); at += solid(p)
    return out if at == whole else None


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
        pages, looked, used, left, blank, part, now, some, dark = [], 0, [], [], 0, [], [], [], []
        for index, page in enumerate(reader.pages[:MAX_PAGES]):
            text, how = pdf_text(path, index, page, looked < MAX_OCR_PAGES)
            looked += 'ocr' in how or 'looked' in how or not text.strip()
            if 'ocr' in how:
                used.append(index + 1)
            if 'part' in how:
                part.append(index + 1)
            if 'now' in how:
                (some if text.strip() else now).append(index + 1)
            if how == 'left':
                left.append(index + 1)
            if how != 'left' and 'now' not in how and not text.strip():   # a page macOS refused is not called empty
                blank += 1
                if shows_something(page):   # empty, or a photograph in which nothing could be made out: that one was not read
                    dark.append(index + 1)
            pages.append(paragraphs(text))
        if used:
            notes.append('text recognition (OCR) was used on ' + cs.spans(used))   # casestore.py finds the pages in it again (`pictured`)
        if left:
            notes.append(f'{len(left)} page(s) that are pictures were not read, because text recognition stops after {MAX_OCR_PAGES} pages ({cs.spans(left)})')
        if part:
            notes.append(partly(part))
        notes += [cs.refused(p, p is some) for p in (now, some) if p]
        if blank:
            notes.append(f'{blank} page(s) have no readable text')
        if dark:
            notes.append('no text could be made out in the picture on ' + cs.spans(dark))
        return pages, '; '.join(notes)
    if ext == '.docx':
        return [[q for item in word(path) for q in paragraphs(item)]], '; '.join(filter(None, ('Word files have no fixed pages; all text is page 1', not_read(path))))
    if ext in ('.txt', '.md', '.csv'):
        text, table = decoded(path)
        if table: notes.append(told(table))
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
        return pages, '; '.join(filter(None, ('each slide is a page', f'{empty} slide(s) have no text' if empty else '', not_read(path))))
    if ext == '.xlsx':
        found, cut = sheets(path)
        unsaved = any('result not saved]' in row for _, rows in found for row in rows)
        return [rows for _, rows in found], '; '.join(filter(None, ('each sheet is a page', 'only the first 20,000 rows were read' if cut else '',
                                                                    'some formulas were saved without a result and are shown as formulas' if unsaved else '', not_read(path))))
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
