"""Text of Word, PowerPoint and Excel files, with nothing but Python's own zip and XML readers. Nothing in a file is run or written to the disk.

The lines come out as on the Mac (caseingest.py): a paragraph or a table row is one line, a slide or a sheet has the number that its own program
shows. What a file holds besides that text is named, never left out without a word. Only reader.py uses this, inside its container."""
import datetime, io, re, zipfile
from xml.parsers import expat

PARTS, UNPACKED = 5000, 150_000_000   # parts of one file, and bytes of all of them unpacked
DEEP, NODES = 256, 3_000_000   # how deep and how large one part may be
ROWS = 20_000   # of all sheets together
MAIN = {'.docx': 'word/', '.xlsx': 'xl/', '.pptx': 'ppt/'}
EMPTY = '–'   # an empty cell between others
GONE = {'del', 'moveFrom', 'Fallback', 'delText', 'instrText'}   # deleted text, second copies and field codes: not what a reader sees


class Bad(ValueError):
    """Why nothing can be read: a code that files.py knows the sentence for."""


# ---- a part as a tree, of which only the local names count

class Node:
    __slots__ = 'name', 'has', 'kids', 'said'
    def __init__(self, name, has): self.name, self.has, self.kids, self.said = name, has, [], []
    def __iter__(self): return iter(self.kids)
    def get(self, key): return next((v for k, v in self.has.items() if k.rpartition('}')[2] == key), None)
    def all(self, *names):
        """The nodes below with these names, in order, without going into one that was found."""
        for k in self.kids:
            if k.name in names: yield k
            else: yield from k.all(*names)
    @property
    def text(self): return ''.join(self.said)


def walk(raw, start, end, said):
    """Goes through one part. A document type is refused, so nothing can be fetched or multiplied by it."""
    p, deep = expat.ParserCreate(namespace_separator='}'), 0
    def opened(name, has):
        nonlocal deep
        deep += 1
        if deep > DEEP: raise Bad('deep')
        start(name.rpartition('}')[2], has)
    def closed(name):
        nonlocal deep
        deep -= 1
        end(name.rpartition('}')[2])
    def typed(*_): raise Bad('damaged')
    p.buffer_text, p.StartElementHandler, p.EndElementHandler, p.CharacterDataHandler, p.StartDoctypeDeclHandler = True, opened, closed, said, typed
    try: p.Parse(raw, True)
    except expat.ExpatError: raise Bad('damaged') from None


def tree(raw):
    top = Node('', {})
    path, count = [top], 0
    def start(name, has):
        nonlocal count
        count += 1
        if count > NODES: raise Bad('large')
        node = Node(name, has)
        path[-1].kids.append(node)
        path.append(node)
    walk(raw, start, lambda name: path.pop(), lambda s: path[-1].said.append(s))
    return top.kids[0]


# ---- the file

class Package:
    def __init__(self, raw, ext):
        try: self.zip = zipfile.ZipFile(io.BytesIO(raw))
        except (zipfile.BadZipFile, ValueError, OverflowError, NotImplementedError): raise Bad('damaged') from None
        parts = self.zip.infolist()
        self.names = {i.filename for i in parts}
        if len(parts) > PARTS or sum(i.file_size for i in parts) > UNPACKED: raise Bad('large')
        if any(i.flag_bits & 1 for i in parts): raise Bad('locked')
        if '[Content_Types].xml' not in self.names or not any(n.startswith(MAIN[ext]) for n in self.names): raise Bad('unlike')

    def raw(self, name):
        try: return self.zip.read(name)   # never more than the size it is listed with
        except MemoryError: raise
        except Exception: raise Bad('damaged') from None   # zipfile and its unpackers raise many kinds

    def tree(self, name): return tree(self.raw(name))

    def leads(self, name, folder):
        """{id: part} of the file that says where a part leads."""
        if name not in self.names: return {}
        return {r.get('Id'): (t[1:] if (t := r.get('Target') or '').startswith('/') else folder + t) for r in self.tree(name)}

    def says(self, *starts):
        """Whether one of the parts whose names begin like this has text besides numbers."""
        for n in sorted(self.names):
            if n.startswith(starts) and n.endswith('.xml') and any(re.search(r'[^\W\d]', l) for l in lines(self.tree(n))): return True
        return False

    def extras(self, folder, **more):
        """What is in the file and not in its text: codes for files.py."""
        found = [code for code, starts in more.items() if self.says(*starts)]
        if any(n.startswith(f'{folder}media/') for n in self.names): found.append('pictures')
        if any(n.startswith((f'{folder}charts/chart', f'{folder}diagrams/data')) for n in self.names): found.append('charts')
        if any(n.startswith(f'{folder}embeddings/') for n in self.names): found.append('embedded')
        return found


TICKS = {'Wingdings': {0x6f: '☐', 0x78: '☒', 0xa8: '☐', 0xfb: '✗', 0xfc: '✓', 0xfd: '☒', 0xfe: '☒'}, 'Wingdings 2': {0x4f: '✗', 0x50: '✓', 0x51: '☒', 0x52: '☒', 0x53: '☒', 0x54: '☒', 0xa3: '☐'}}   # signs of a font, which are no letters


def chosen(node):
    """What somebody ticked or chose in a form of Word."""
    has = {k.name: k.get('val') for k in node}
    if node.name == 'sym':
        c = node.get('char') or ''
        return TICKS.get(node.get('font'), {}).get(int(c, 16) & 0xff, '') if re.fullmatch('[0-9A-Fa-f]{4}', c) else ''
    if node.name == 'checkBox': return '☐' if has.get('checked', has.get('default', '0')) in ('0', 'false', 'off') else '☒'
    names, n = [k.get('val') or '' for k in node if k.name == 'listEntry'], has.get('result') or has.get('default') or '0'
    return names[int(n)] if re.fullmatch('[0-9]{1,3}', n) and int(n) < len(names) else ''


def run(node):
    """The text of one paragraph. Its pieces are joined as they stand: a word in two styles is one word."""
    if node.name in GONE: return ''
    if node.name == 't': return node.text
    if node.name in ('checkBox', 'ddList', 'sym'): return chosen(node)
    return {'tab': '\t', 'br': '\n', 'cr': '\n', 'noBreakHyphen': '-'}.get(node.name, '') + ''.join([run(k) for k in node]) + ('\n' if node.name == 'p' else '')


def row(cells):
    """One line for a row of a table. An empty cell is a dash, so that what comes after it stays in its column; the empty ones at the end are left out. A number stands for so many of them."""
    while cells and type(cells[-1]) is int or cells[-1:] == ['']: cells.pop()
    return ' | '.join(f'({c} empty cells)' if type(c) is int else c or EMPTY for c in cells)


def wide(cell):
    """How many columns a cell of Word takes."""
    n = next((g.get('val') or '' for p in cell if p.name == 'tcPr' for g in p if g.name == 'gridSpan'), '')
    return min(int(n), 60) if n.isascii() and n.isdigit() else 1


def lines(node):
    """Paragraphs and table rows below `node`, in reading order. The cells of a row stay together."""
    out = []
    for k in node:
        if k.name == 'p': out += [t for t in run(k).split('\n') if t.strip()]
        elif k.name == 'tr':
            if said := row([t for c in k.all('tc') for t in (' '.join(' '.join(lines(c)).split()), *[''] * (wide(c) - 1))]): out.append(said)
        elif k.name not in GONE: out += lines(k)
    return out


def word(raw):
    """[(name, lines)] with one entry, and the codes of what else is there."""
    z = Package(raw, '.docx')
    if (main := 'word/document.xml') not in z.names:   # some programs name it otherwise
        main = next((p.get('PartName').lstrip('/') for p in z.tree('[Content_Types].xml') if (p.get('ContentType') or '').endswith('document.main+xml') and p.get('PartName')), '')
        if main not in z.names: raise Bad('damaged')
    return [('', lines(z.tree(main)))], z.extras('word/', notes=['word/footnotes', 'word/endnotes'], comments=['word/comments'], margins=['word/header', 'word/footer'])


def slides(raw):
    """A slide without text is an empty list, so that the number of a slide is the one PowerPoint shows."""
    z = Package(raw, '.pptx')
    there = [n for n in z.names if re.fullmatch(r'ppt/slides/slide\d+\.xml', n)]
    where, order = z.leads('ppt/_rels/presentation.xml.rels', 'ppt/'), []
    if 'ppt/presentation.xml' in z.names:
        for s in z.tree('ppt/presentation.xml').all('sldId'):
            order.append(where.get(next((v for k, v in s.has.items() if k.endswith('}id')), None)))   # its `id` without a namespace is another number
    if not order or not set(order) <= set(there): order = sorted(there, key=lambda n: int(re.sub(r'\D', '', n)))
    return [('', lines(z.tree(n))) for n in order], z.extras('ppt/', speaker=['ppt/notesSlides/'], comments=['ppt/comments/'])


# ---- Excel: a cell holds a number, and only its style says that it is a date

DATES = {*range(14, 23), 45, 46, 47}   # the styles that every Excel knows by number
TAKEN = re.compile(r'".*?"|\[(?!hh?\]|mm?\]|ss?\])[^\]]*\]')   # words, colours and currencies in a style
SAID = re.compile(r'"[^"]*"|\\.|\[[^\]]*\]')   # a percent sign in quotes or behind a backslash is only shown, and the number is not a hundredth
LASTING = re.compile(r'\[(?:hh?|mm?|ss?)\]', re.I)


def styles(z):
    """(styles that show a date or time, those of them that show how long something lasts, styles that show hundredths)"""
    if 'xl/styles.xml' not in z.names: return set(), set(), set()
    top = z.tree('xl/styles.xml')
    own = {f.get('numFmtId'): (f.get('formatCode') or '').split(';')[0] for f in top.all('numFmt')}
    whole = {f.get('numFmtId'): f.get('formatCode') or '' for f in top.all('numFmt')}
    dates, lasting, parts = set(), set(), set()
    for n, x in enumerate(x for group in top if group.name == 'cellXfs' for x in group):
        id = x.get('numFmtId') or '0'
        code = own.get(id)
        if '%' in SAID.sub('', whole[id]) if id in whole else id in ('9', '10'): parts.add(n)
        if re.search(r'(?<![_\\])[dmhys]', TAKEN.sub('', code), re.I) if code is not None else id.isdigit() and int(id) in DATES:
            dates.add(n)
            if LASTING.search(code) if code is not None else id == '46': lasting.add(n)
    return dates, lasting, parts


def moment(days, first, lasts):
    """The date, time or length of time that a number stands for, in the words of Python, as on the Mac."""
    if lasts:
        t = datetime.timedelta(days=days)
        return str(datetime.timedelta(seconds=t.total_seconds() // 1, microseconds=round(t.microseconds, -3)) if t.microseconds else t)
    day, part = divmod(days, 1)
    rest = datetime.timedelta(milliseconds=round(part * 86_400_000))
    if 0 <= days < 1 and not rest.days: return str((datetime.datetime.min + rest).time())
    if 0 < days < 60 and first.year == 1899: day += 1   # Excel counts a 29 February 1900 that never was
    return str(first + datetime.timedelta(days=day) + rest).removesuffix(' 00:00:00')


def strings(z):
    """The texts that cells refer to by number."""
    if 'xl/sharedStrings.xml' not in z.names: return []
    return [whole(si) for si in z.tree('xl/sharedStrings.xml') if si.name == 'si']


def whole(node): return ''.join(t.text for k in node if k.name in ('t', 'r') for t in ([k] if k.name == 't' else [t for t in k if t.name == 't']))   # not how it is pronounced


def column(place):
    """The number of the column in a name such as AB12, or 0."""
    n = 0
    for c in re.match('[A-Z]{0,3}', place)[0]: n = n * 26 + ord(c) - 64
    return n


class Full(Exception): pass


def sheets(raw):
    """[(name of the sheet, rows)], and the codes of what else is there. A value stays in one line with its label."""
    z = Package(raw, '.xlsx')
    if 'xl/workbook.xml' not in z.names: raise Bad('damaged')
    book, where = z.tree('xl/workbook.xml'), z.leads('xl/_rels/workbook.xml.rels', 'xl/')
    first = datetime.datetime(1904, 1, 1) if any((p.get('date1904') or '') in ('1', 'true') for p in book.all('workbookPr')) else datetime.datetime(1899, 12, 30)
    texts, (dates, lasting, parts) = strings(z), styles(z)
    out, count, odd = [], 0, set()

    def shown(kind, style, value, own):
        """A cell as text, or '' for an empty one."""
        if kind == 'inlineStr': return own
        if not value: return ''
        try:
            if kind == 's': return texts[int(value)]
            if kind == 'b': return str(bool(int(value)))
            if kind != 'n': return value
            number = float(value) if any(c in value for c in '.eE') else int(value)
        except (ValueError, IndexError, OverflowError): raise Bad('damaged') from None
        if style in parts: return f'{number * 100:.10g}%'
        if style not in dates: return str(number)
        try: return moment(number, first, style in lasting)
        except (OverflowError, ValueError): return '#VALUE!'

    def rows(name):
        """The rows of one sheet, read without building a tree, for it can be very large."""
        nonlocal count
        found, cells, cell, text, inside, at = [], [], None, [], [], 0   # `at`: the column of the cell before
        def start(name, has):
            nonlocal cell, at
            inside.append(name)
            if name == 'row': cells.clear(); at = 0
            elif name == 'c':
                gap, at = max(0, column(has.get('r', '')) - at - 1), max(column(has.get('r', '')), at + 1)   # a file does not name the cells that are empty
                cells.extend([''] * gap if gap <= 30 else [gap])
                cell = [has.get('t', 'n'), has.get('s', '0'), '', '', '']; text.clear()
            elif name in ('v', 't', 'f'): text.clear()
        def end(name):
            nonlocal cell, count
            inside.pop()
            if cell and name == 'v': cell[2] = ''.join(text)
            elif cell and name == 't' and 'rPh' not in inside: cell[3] += ''.join(text)
            elif cell and name == 'f': cell[4] = '[formula =' + ''.join(text) + ', result not saved]' if text else '[formula, result not saved]'
            elif cell and name == 'c':
                if cell[4] and not cell[2]: odd.add('formulas')
                said = ' '.join(shown(cell[0], int(cell[1]) if cell[1].isdigit() else 0, cell[2], cell[3]).split()) or cell[4]
                cells.append(said)
                cell = None
            elif name == 'row' and (said := row(cells)):
                if count >= ROWS: raise Full
                found.append(said)
                count += 1
        try: walk(z.raw(name), start, end, text.append)
        except Full: odd.add('rows')
        return found

    for s in book.all('sheet'):
        part = where.get(next((v for k, v in s.has.items() if k.endswith('}id')), None))
        if part is None or part.startswith('xl/chartsheets/'): continue   # a sheet that is one chart; it is named below
        if part not in z.names: raise Bad('damaged')
        out.append((s.get('name') or '', [] if 'rows' in odd else rows(part)))
    return out, sorted(odd) + z.extras('xl/', comments=['xl/comments', 'xl/threadedComments/'], boxes=['xl/drawings/drawing'])
