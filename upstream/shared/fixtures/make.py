"""Writes the files of world.json.   python make.py <new or empty folder>

Only the standard library, and the same bytes on every system: nothing is compressed, dated or named after the machine.
The documents are for reading by programs. They hold what a reader needs and no layout worth looking at."""
import io, json, pathlib, sys, zipfile
from xml.sax.saxutils import escape

HERE = pathlib.Path(__file__).resolve().parent
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
OFFICE = 'http://schemas.openxmlformats.org/'
REL = OFFICE + 'officeDocument/2006/relationships'


def world(): return json.loads((HERE / 'world.json').read_text('utf-8'))


def wrapped(text, width=84):
    lines = ['']
    for word in text.split():
        if len(lines[-1]) + len(word) > width: lines.append('')
        lines[-1] = (lines[-1] + ' ' + word).strip()
    return lines


def pdf(pages):
    kids = [4 + 2 * n for n in range(len(pages))]
    objects = ['<< /Type /Catalog /Pages 2 0 R >>', '<< /Type /Pages /Kids [%s] /Count %d >>' % (' '.join('%d 0 R' % k for k in kids), len(pages)),
               '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>']
    for k, paragraphs in zip(kids, pages):
        lines = [l for p in paragraphs for l in wrapped(p) + ['']]
        shown = '\n'.join('(%s) Tj T*' % l.replace('\\', r'\\').replace('(', r'\(').replace(')', r'\)') for l in lines)
        stream = 'BT /F1 11 Tf 16 TL 60 780 Td\n%s\nET' % shown
        objects += ['<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> /Contents %d 0 R >>' % (k + 1),
                    '<< /Length %d >>\nstream\n%s\nendstream' % (len(stream.encode('cp1252')), stream)]
    out, places = b'%PDF-1.4\n', []
    for n, body in enumerate(objects, 1):
        places.append(len(out))
        out += ('%d 0 obj\n%s\nendobj\n' % (n, body)).encode('cp1252')
    table = ''.join('%010d 00000 n \n' % p for p in places)
    return out + ('xref\n0 %d\n0000000000 65535 f \n%strailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(objects) + 1, table, len(objects) + 1, len(out))).encode()


def package(main, kind, parts, links=()):
    """An Office file. `parts`: [(name, content type, XML)], `links`: [(type, target)] of the main part."""
    link = lambda n, t, target: '<Relationship Id="rId%d" Type="%s/%s" Target="%s"/>' % (n, REL, t, target)
    links_of = lambda rows: HEAD + '<Relationships xmlns="%spackage/2006/relationships">%s</Relationships>' % (OFFICE, ''.join(link(n, *r) for n, r in enumerate(rows, 1)))
    types = ''.join('<Override PartName="/%s" ContentType="application/vnd.openxmlformats-officedocument.%s+xml"/>' % (n, t) for n, t, _ in parts)
    files = [('[Content_Types].xml', HEAD + '<Types xmlns="%spackage/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>%s</Types>' % (OFFICE, types)),
             ('_rels/.rels', links_of([('officeDocument', main)]))]
    if links: files.append(('%s/_rels/%s.rels' % tuple(main.split('/')), links_of(links)))
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        for name, text in files + [(n, HEAD + x) for n, _, x in parts]:
            info = zipfile.ZipInfo(name)   # 1980, not compressed
            info.create_system = 0         # or it would name the system it was made on
            z.writestr(info, text.encode('utf-8'))
    return out.getvalue()


def docx(d):
    p = lambda t: '<w:p><w:r><w:t xml:space="preserve">%s</w:t></w:r></w:p>' % escape(t)
    rows = ''.join('<w:tr>%s</w:tr>' % ''.join('<w:tc><w:tcPr><w:tcW w:w="3000" w:type="dxa"/></w:tcPr>%s</w:tc>' % p(c) for c in r) for r in d['table'])
    body = ''.join(map(p, d['text'])) + '<w:tbl><w:tblPr/><w:tblGrid>%s</w:tblGrid>%s</w:tbl><w:p/>' % ('<w:gridCol w:w="3000"/>' * len(d['table'][0]), rows)
    return package('word/document.xml', 'word', [('word/document.xml', 'wordprocessingml.document.main', '<w:document xmlns:w="%swordprocessingml/2006/main"><w:body>%s</w:body></w:document>' % (OFFICE, body))])


def xlsx(d):
    ns, texts = 'xmlns="%sspreadsheetml/2006/main"' % OFFICE, []

    def cell(r, c, v):
        at = 'ABCDEFGH'[c] + str(r)
        if not isinstance(v, str): return '<c r="%s"><v>%s</v></c>' % (at, v)
        if v not in texts: texts.append(v)
        return '<c r="%s" t="s"><v>%d</v></c>' % (at, texts.index(v))   # texts live in a part of their own, as Excel saves them
    sheets = [('xl/worksheets/sheet%d.xml' % n, 'spreadsheetml.worksheet', '<worksheet %s><sheetData>%s</sheetData></worksheet>' % (ns, ''.join('<row r="%d">%s</row>' % (r, ''.join(cell(r, c, v) for c, v in enumerate(row))) for r, row in enumerate(rows, 1))))
              for n, (_, rows) in enumerate(d['sheets'], 1)]
    book = '<workbook %s xmlns:r="%s"><sheets>%s</sheets></workbook>' % (ns, REL, ''.join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (escape(name), n, n) for n, (name, _) in enumerate(d['sheets'], 1)))
    shared = '<sst %s count="%d" uniqueCount="%d">%s</sst>' % (ns, len(texts), len(texts), ''.join('<si><t>%s</t></si>' % escape(t) for t in texts))
    return package('xl/workbook.xml', 'xl', [('xl/workbook.xml', 'spreadsheetml.sheet.main', book), *sheets, ('xl/sharedStrings.xml', 'spreadsheetml.sharedStrings', shared)],
                   [('worksheet', 'worksheets/sheet%d.xml' % n) for n in range(1, len(sheets) + 1)] + [('sharedStrings', 'sharedStrings.xml')])


def pptx(d):
    ns = 'xmlns:a="%sdrawingml/2006/main" xmlns:r="%s" xmlns:p="%spresentationml/2006/main"' % (OFFICE, REL, OFFICE)
    box = lambda n, t: '<p:sp><p:nvSpPr><p:cNvPr id="%d" name="Text %d"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr/><p:txBody><a:bodyPr/><a:p><a:r><a:t>%s</a:t></a:r></a:p></p:txBody></p:sp>' % (n + 1, n, escape(t))
    slide = lambda texts: '<p:sld %s><p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>%s</p:spTree></p:cSld></p:sld>' % (ns, ''.join(box(n, t) for n, t in enumerate(texts, 1)))
    count = range(1, len(d['slides']) + 1)
    show = '<p:presentation %s><p:sldIdLst>%s</p:sldIdLst><p:sldSz cx="9144000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>' % (ns, ''.join('<p:sldId id="%d" r:id="rId%d"/>' % (255 + n, n) for n in count))
    return package('ppt/presentation.xml', 'ppt', [('ppt/presentation.xml', 'presentationml.presentation.main', show)] + [('ppt/slides/slide%d.xml' % n, 'presentationml.slide', slide(t)) for n, t in zip(count, d['slides'])],
                   [('slide', 'slides/slide%d.xml' % n) for n in count])


def text(d):
    again, times = d.get('repeat', ('', 0))
    lines = [again % n for n in range(1, times + 1)] + d['text']
    return (('\n' if d['file'].endswith('.csv') else '\n\n').join(lines) + '\n').encode('utf-8')


MAKERS = {'.pdf': lambda d: pdf(d['pages']), '.docx': docx, '.xlsx': xlsx, '.pptx': pptx, '.txt': text, '.csv': text}


def files(w):
    """Everything the world consists of, as {name: bytes}. A missing file is not in it."""
    out = {d['file']: MAKERS[pathlib.PurePosixPath(d['file']).suffix](d) for d in w['documents']}
    out.update({f['file']: out[f['from']][:f['keep']] for f in w['failures'] if 'from' in f})
    out.update({c['file']: (c['raw'] if 'raw' in c else json.dumps(c['data'], ensure_ascii=False, indent=1)).encode('utf-8') for c in w['chats']})
    return out


def make(folder):
    folder = pathlib.Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if any(folder.iterdir()): raise SystemExit('That folder is not empty.')
    made = files(world())
    for name, data in made.items(): (folder / name).write_bytes(data)
    return made


if __name__ == '__main__':
    if len(sys.argv) != 2: raise SystemExit(__doc__)
    print('%d files written' % len(make(sys.argv[1])))
