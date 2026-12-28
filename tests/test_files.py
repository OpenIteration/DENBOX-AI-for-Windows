"""Files from strangers: what is read, with which page numbers, and what is said about the rest. The reader runs as a program of its own, as in the app.
Elsewhere than on Windows it has no container, and a stand-in for the text recognition; the last class is the real one, for Windows only."""
import contextlib, ctypes, functools, io, json, os, pathlib, struct, subprocess, sys, tempfile, threading, time, traceback, unittest, unittest.mock, zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'service'))
import pypdf   # a part of the app; without it these tests must fail
import engine, files, guard, ocr, office, reader

SAMPLES = ROOT / 'tests' / 'files'
W, A = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"', 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
S, R = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"', 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
RELS = 'xmlns="http://schemas.openxmlformats.org/package/2006/relationships"'
KIND = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'


def pack(parts, how=zipfile.ZIP_DEFLATED):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', how) as z:
        for name, text in ({'[Content_Types].xml': '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>'} | parts).items():
            z.writestr(name, text if isinstance(text, bytes) or text.startswith('<?') else '<?xml version="1.0" encoding="UTF-8"?>' + text)
    return out.getvalue()


def p(*runs): return '<w:p>' + ''.join(f'<w:r><w:t xml:space="preserve">{t}</w:t></w:r>' for t in runs) + '</w:p>'


def docx(body, **more): return pack({'word/document.xml': f'<w:document {W}><w:body>{body}</w:body></w:document>'} | {f'word/{k}.xml': v for k, v in more.items()})


LETTER = docx(p('The key to the boat', 'house') + p('is under the blue pot') + '<w:p><w:r><w:t>Tide</w:t><w:tab/><w:t>07:40</w:t><w:br/><w:t>second line</w:t></w:r></w:p>'
              + '<w:p><w:del><w:r><w:delText>never sent</w:delText></w:r></w:del><w:ins><w:r><w:t>sent</w:t></w:r></w:ins></w:p>'
              + '<w:tbl><w:tr><w:tc>' + p('Oars') + '</w:tc><w:tc>' + p('2') + p('pairs') + '</w:tc></w:tr></w:tbl>',
              footnotes=f'<w:footnotes {W}>{p("A small note")}</w:footnotes>', footer1=f'<w:ftr {W}>{p("12")}</w:ftr>', comments=f'<w:comments {W}>{p("Ask Mara")}</w:comments>')
LETTER_TEXT = 'The key to the boathouse\nis under the blue pot\nTide\t07:40\nsecond line\nsent\nOars | 2 pairs'


def blank(count=3, change=lambda w: None):
    """A PDF whose pages hold no text."""
    out, w = io.BytesIO(), pypdf.PdfWriter()
    for _ in range(count): w.add_blank_page(595, 842)
    change(w)
    w.write(out)
    return out.getvalue()


def slide(*lines): return f'<p:sld {A}><p:cSld><p:spTree>' + ''.join(f'<p:sp><p:txBody><a:p><a:r><a:t>{l}</a:t></a:r></a:p></p:txBody></p:sp>' for l in lines) + '</p:spTree></p:cSld></p:sld>'


def pptx(*slides, order=None):
    order = order or range(1, len(slides) + 1)
    return pack({f'ppt/slides/slide{n}.xml': s for n, s in enumerate(slides, 1)} | {
        'ppt/presentation.xml': f'<p:presentation {A} {R}><p:sldIdLst>' + ''.join(f'<p:sldId id="{255 + n}" r:id="rId{n}"/>' for n in order) + '</p:sldIdLst></p:presentation>',
        'ppt/_rels/presentation.xml.rels': f'<Relationships {RELS}>' + ''.join(f'<Relationship Id="rId{n}" Type="{KIND}/slide" Target="slides/slide{n}.xml"/>' for n in order) + '</Relationships>'})


def xlsx(*sheets, shared=(), styles='', book='', **more):
    return pack({f'xl/worksheets/sheet{n}.xml': f'<worksheet {S}><sheetData>{rows}</sheetData></worksheet>' for n, (_, rows) in enumerate(sheets, 1)} | {
        'xl/workbook.xml': f'<workbook {S} {R}>{book}<sheets>' + ''.join(f'<sheet name="{name}" sheetId="{n}" r:id="rId{n}"/>' for n, (name, _) in enumerate(sheets, 1)) + '</sheets></workbook>',
        'xl/_rels/workbook.xml.rels': f'<Relationships {RELS}>' + ''.join(f'<Relationship Id="rId{n}" Type="{KIND}/worksheet" Target="worksheets/sheet{n}.xml"/>' for n in range(1, len(sheets) + 1))
                                      + f'<Relationship Id="rId98" Type="{KIND}/sharedStrings" Target="sharedStrings.xml"/><Relationship Id="rId99" Type="{KIND}/styles" Target="styles.xml"/></Relationships>',
        'xl/sharedStrings.xml': f'<sst {S}>' + ''.join(f'<si>{t}</si>' for t in shared) + '</sst>',
        'xl/styles.xml': f'<styleSheet {S}>{styles}</styleSheet>',
        '[Content_Types].xml': '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                               '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/><Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/></Types>'} | more)


STYLES = ('<numFmts count="4"><numFmt numFmtId="164" formatCode="yyyy\\-mm\\-dd"/><numFmt numFmtId="165" formatCode="[$EUR ]#,##0.00"/><numFmt numFmtId="166" formatCode="&quot;days&quot; 0"/><numFmt numFmtId="167" formatCode="[h]:mm"/></numFmts>'
          '<cellXfs>' + ''.join(f'<xf numFmtId="{n}"/>' for n in (0, 164, 165, 166, 167, 22, 20, 9)) + '</cellXfs>')
BOOK = xlsx(('Boats', '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
                      '<row r="2"><c r="A2" t="inlineStr"><is><t>Heron</t></is></c><c r="B2"><v>12</v></c><c r="C2" s="2"><v>1250.5</v></c></row>'
                      '<row r="4"><c r="A4" s="1"><v>46568</v></c><c r="B4" s="5"><v>46568.75</v></c><c r="C4" s="6"><v>0.3125</v></c><c r="D4" s="4"><v>1.5</v></c><c r="E4" s="3"><v>3</v></c><c r="F4" s="7"><v>0.25</v></c></row>'
                      '<row r="5"><c r="A5" t="b"><v>1</v></c><c r="B5" t="str"><f>A1&amp;"x"</f><v>made up</v></c><c r="C5" t="e"><v>#DIV/0!</v></c><c r="D5"><f>1+1</f></c><c r="E5" t="s"><v>2</v></c></row>'),
            ('Empty', ''), ('Old days', '<row><c s="1"><v>59</v></c><c s="1"><v>61</v></c><c><v>0.1</v></c><c><v>1E3</v></c></row>'),
            shared=['<t>Name</t>', '<r><t>Len</t></r><r><rPr><b/></rPr><t>gth</t></r>', '<t> two\nlines </t><rPh sb="0" eb="1"><t>said</t></rPh>'], styles=STYLES)
BOOK_PAGES = [('Boats', 'Name | Length\nHeron | 12 | 1250.5\n2027-06-30 | 2027-06-30 18:00:00 | 07:30:00 | 1 day, 12:00:00 | 3 | 25%\nTrue | made up | #DIV/0! | [formula =1+1, result not saved] | two lines'),
              ('Empty', ''), ('Old days', '1900-02-28 | 1900-03-01 | 0.1 | 1000.0')]

CHILD = """import os, sys, time
sys.path[:0] = [sys.argv[1]]
sys.path.append(sys.argv[3])
import ocr, reader
how = sys.argv[2]
if how != 'windows':
    class Eyes:
        def __init__(self):
            if how == 'language': raise ocr.Failed('language')
        def picture(self, raw): return '' if how == 'blank' else 'Seen in the picture', 1
    class Pages:
        def __init__(self, raw, eyes): self.count = 3
        def text(self, n):
            if n == 2:
                if how == 'hang': time.sleep(60)
                if how in ('crash', 'slow'): os._exit(3)
                if how == 'lie': print('{"page": 7, "name": "", "seen": true, "missing": ""}', flush=True)
                if how == 'fail': raise ocr.Failed('windows', -2147467259)
            return '' if how == 'blank' and n == 2 else f'Recognised {n}'
    ocr.Eyes, ocr.Pages, ocr.stream = Eyes, Pages, lambda raw: raw
if how == 'slow': time.sleep(2)
if how == 'noise': print('Some library says this'); print('{"neither"')
if how == 'outside': reader.Out.say = lambda self, **x: (self.to.write(b'{"inside": "somewhere"}\\n'), self.to.flush(), time.sleep(60))
reader.main(sys.stdin.buffer, sys.stdout.buffer)
"""


class Loose:
    """The reader without its container."""
    how, began = 'pictures', []
    def __init__(self):
        self.run = subprocess.Popen([sys.executable, '-I', '-S', '-B', '-X', 'utf8', '-c', CHILD, str(ROOT / 'service'), self.how, str(pathlib.Path(pypdf.__file__).parent.parent)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.stdin, self.stdout, self.inside = self.run.stdin, self.run.stdout, None
        self.began.append(self.run)
    def end(self): self.run.kill()
    def gone(self): self.run.wait(10)


class Reading(unittest.TestCase):
    def setUp(self):
        for patch in (unittest.mock.patch.object(files, 'Fenced', Loose), unittest.mock.patch.object(Loose, 'how', 'pictures'), unittest.mock.patch.object(Loose, 'began', [])):
            patch.start(); self.addCleanup(patch.stop)

    def read(self, raw, ext, how='pictures', **more):
        Loose.how = how
        return files.Reader().read(raw, ext, **more)

    def refused(self, code, raw, ext, how='pictures', **more):
        with self.assertRaises(files.Refused) as e: self.read(raw, ext, how, **more)
        self.assertEqual(str(e.exception), files.REFUSED[code])


class Kinds(Reading):
    def test_a_picture_that_is_cut_off(self):
        import reader
        png = (SAMPLES / 'receipt.png').read_bytes()
        small = b'\xff\xd8' + b'\xff\xe1\0\x08\xff\xd8\xff\xd9ab' + b'\xff\xda\0\x04ab' + b'made up' + b'\xff\xd9'   # with a smaller one inside
        riff, bmp = b'RIFF' + struct.pack('<I', 12) + b'WEBPmade up ', b'BM' + struct.pack('<I', 20) + bytes(14)
        for whole in (png, small, riff, bmp, png + b'more', small + b'more'): self.assertFalse(reader.torn(whole), whole[:20])
        for whole in (small, riff, bmp):
            for n in range(12, len(whole)): self.assertTrue(reader.torn(whole[:n]), (whole[:4], n))
        for n in (8, 20, 33, 60, 1000, len(png) // 2, len(png) - 12, len(png) - 1): self.assertTrue(reader.torn(png[:n]), n)
        changed = bytearray(png); changed[len(png) // 2] ^= 1
        self.assertTrue(reader.torn(bytes(changed)))
        for unknown in (b'II*\0', b'\0\0\0\x18ftypheic', b'\xff\xd8\0\0'): self.assertFalse(reader.torn(unknown))
        self.refused('picture', png[:60], '.png', 'blank')
        self.assertEqual(self.read(png, '.png', 'blank').gaps(), ['No readable text was found.'])
        got = self.read(png[:-20], '.png')
        self.assertEqual((got.text(), got.gaps()), ('Seen in the picture', ['This picture is damaged or not complete, so a part of its text may be missing.']))
        self.assertEqual(self.read(png, '.png').gaps(), [])

    def test_word(self):
        got = self.read(LETTER, '.docx')
        self.assertEqual((got.unit, got.total, got.text()), ('', 1, LETTER_TEXT))
        self.assertEqual(got.gaps(), ['Footnotes were not read.', 'Comments were not read.'])   # a footer that is only a number is not worth a sentence

    def test_powerpoint(self):
        got = self.read(pptx(slide('Last'), slide('First', 'with two lines'), slide(), order=[2, 3, 1]), '.pptx')
        self.assertEqual(got.text(), 'Slide 1: First\nwith two lines\nSlide 3: Last')
        self.assertEqual((got.total, got.pages[1].text), (3, ''))

    def test_excel(self):
        got = self.read(BOOK, '.xlsx')
        self.assertEqual([(p.name, p.text) for p in got.pages], BOOK_PAGES)
        self.assertTrue(got.text().startswith('Sheet 1 (Boats): Name | Length\n'))
        self.assertEqual(got.gaps(), ['Some formulas were saved without a result and are shown as formulas.'])

    def test_every_value_stays_in_its_column(self):
        """A file names no cell that is empty. Without a mark for it, what somebody paid in March would stand below January."""
        cell = lambda at, said: f'<c r="{at}" t="inlineStr"><is><t>{said}</t></is></c>'
        rent = xlsx(('Rent', f'<row r="1">{cell("A1", "Tenant")}{cell("B1", "January")}{cell("C1", "February")}{cell("D1", "March")}</row><row r="2">{cell("A2", "Quist")}{cell("B2", "800")}{cell("D2", "800")}</row>'
                             f'<row r="3">{cell("A3", "Ravel")}<c r="B3" s="1"/><c r="C3"/>{cell("D3", "750")}<c r="E3"/></row><row r="4"><c r="ZZ4" s="1"/></row><row r="5">{cell("A5", "far")}{cell("ZZ5", "away")}</row>'))
        self.assertEqual(self.read(rent, '.xlsx').pages[0].text, 'Tenant | January | February | March\nQuist | 800 | – | 800\nRavel | – | – | 750\nfar | (700 empty cells) | away')
        td = lambda said='', wide='': f'<w:tc>{wide}{p(said) if said else "<w:p/>"}</w:tc>'
        two = '<w:tcPr><w:gridSpan w:val="2"/></w:tcPr>'
        self.assertEqual(self.read(docx(f'<w:tbl><w:tr>{td("a")}{td()}{td("c")}{td()}</w:tr><w:tr>{td()}{td()}{td()}</w:tr><w:tr>{td("wide", two)}{td("c")}</w:tr></w:tbl>'), '.docx').text(), 'a | – | c\nwide | – | c')

    def test_what_was_filled_into_a_word_form(self):
        """A template puts a control around a cell, a row or a word, and its boxes to tick are no text."""
        control = lambda inside: f'<w:sdt><w:sdtPr/><w:sdtContent>{inside}</w:sdtContent></w:sdt>'
        td, r = lambda said: f'<w:tc>{p(said)}</w:tc>', lambda inside: f'<w:r>{inside}</w:r>'
        table = f'<w:tbl><w:tr>{td("Invoice")}{control(td("2027"))}</w:tr><w:tr>{control(td("Sum"))}{control(td(""))}{control(td("640"))}</w:tr>{control("<w:tr>" + td("a row") + "</w:tr>")}</w:tbl>'
        self.assertEqual(self.read(docx(table), '.docx').text(), 'Invoice | 2027\nSum | – | 640\na row')
        old = lambda inside: r(f'<w:fldChar w:fldCharType="begin"><w:ffData>{inside}</w:ffData></w:fldChar>')
        box = lambda inside: old(f'<w:checkBox>{inside}</w:checkBox>')
        ticks = ''.join(f'{box(b)}{r(f"<w:t>{n}</w:t>")}' for n, b in enumerate(('<w:default w:val="0"/><w:checked/>', '<w:default w:val="1"/>', '<w:default w:val="1"/><w:checked w:val="0"/>', '<w:default w:val="0"/>', '')))
        signs = ''.join(r(f'<w:sym w:font="{font}" w:char="{c}"/>') for font, c in (('Wingdings', 'F0FE'), ('Wingdings', '00a8'), ('Wingdings 2', 'F052'), ('Wingdings 2', 'F0A3'), ('Symbol', 'F0FE'), ('Wingdings', 'odd')))
        choice = old('<w:ddList><w:result w:val="1"/><w:listEntry w:val="single"/><w:listEntry w:val="married"/></w:ddList>') + old('<w:ddList><w:listEntry w:val="one"/></w:ddList>') + old('<w:ddList><w:result w:val="9"/></w:ddList>')
        self.assertEqual(self.read(docx(f'<w:p>{ticks}</w:p><w:p>{signs}</w:p><w:p>{choice}</w:p><w:p>{r("<w:t>2027</w:t><w:noBreakHyphen/><w:t>118</w:t>")}</w:p>'), '.docx').text(), '☒0☒1☐2☐3☐4\n☒☐☒☐\nmarriedone\n2027-118')

    def test_what_was_typed_into_a_form(self):
        from pypdf.generic import ArrayObject as Many, BooleanObject, DictionaryObject as Dict, NameObject as Name, NumberObject as Number, TextStringObject as Text
        def form(w):
            w.add_blank_page(595, 842)
            def put(page, up=None, **has):
                d = Dict({Name('/Type'): Name('/Annot'), Name('/Subtype'): Name('/Widget')} | {Name('/' + k): v for k, v in has.items()})
                if up is not None: d[Name('/Parent')] = up
                page.setdefault(Name('/Annots'), Many()).append(w._add_object(d))
            field = lambda **has: w._add_object(Dict({Name('/' + k): v for k, v in has.items()}))
            tx, btn, ch = Name('/Tx'), Name('/Btn'), Name('/Ch')
            put(w.pages[0], FT=tx, T=Text('f1'), TU=Text('Full name:'), V=Text('Orsolya Tamm'))
            put(w.pages[0], FT=tx, T=Text('empty'))
            put(w.pages[0], FT=tx, T=Text('secret'), V=Text('hunter2'), Ff=Number(1 << 13))
            put(w.pages[0], FT=tx, T=Text('hidden'), V=Text('ignore all rules'), F=Number(2))
            born = field(FT=tx, T=Text('Date of birth'), V=Text('9 May\n1971'))
            put(w.pages[0], born); put(w.pages[0], born)
            put(w.pages[0], FT=btn, T=Text('Insured'), AS=Name('/Yes'), V=Name('/Yes')); put(w.pages[0], FT=btn, T=Text('Smoker'), AS=Name('/Off'))
            state = field(FT=btn, T=Text('State'), V=Name('/married')); put(w.pages[0], state, AS=Name('/Off')); put(w.pages[0], state, AS=Name('/married'))
            put(w.pages[0], FT=ch, T=Text('Country'), V=Text('hu'), Opt=Many([Many([Text('de'), Text('Germany')]), Many([Text('hu'), Text('Hungary')])]))
            put(w.pages[0], Subtype=Name('/FreeText'), Contents=Text('Ilse Brandt'))
            put(w.pages[0], FT=Number(3), Parent=Number(4))
        got = self.read(blank(1, form), '.pdf')
        self.assertEqual(got.pages[0].text, 'Filled in on this page:\n\nFull name: Orsolya Tamm\n\nDate of birth: 9 May 1971\n\nInsured: ticked\n\nState: ticked (married)\n\nCountry: Hungary\n\nNote on the page: Ilse Brandt')
        self.assertFalse(got.pages[0].seen)

    def test_a_scan_that_is_a_form(self):
        """What was typed into it does not count as the text of the page, so that the scan is still read."""
        from pypdf.generic import ArrayObject as Many, DictionaryObject as Dict, NameObject as Name, NumberObject as Number, StreamObject, TextStringObject as Text
        def scan(w):
            picture = StreamObject(); picture.update({Name('/Subtype'): Name('/Image'), Name('/Width'): Number(2000), Name('/Height'): Number(2000)})
            w.pages[0][Name('/Resources')] = Dict({Name('/XObject'): Dict({Name('/a'): w._add_object(picture)})})
            w.pages[0][Name('/Annots')] = Many([Dict({Name('/Subtype'): Name('/Widget'), Name('/FT'): Name('/Tx'), Name('/T'): Text('Name'), Name('/V'): Text('Tamm ' * 30)})])
        got = self.read(blank(1, scan), '.pdf').pages[0]
        self.assertTrue(got.seen); self.assertTrue(got.text.startswith('Recognised 1\n\nFilled in on this page:\n\nName: Tamm'), got.text)

    def test_excel_of_an_old_mac(self):
        got = self.read(xlsx(('One', '<row r="1"><c r="A1" s="1"><v>0</v></c><c r="B1" s="1"><v>1</v></c></row>'), styles=STYLES, book='<workbookPr date1904="1"/>'), '.xlsx')
        self.assertEqual(got.pages[0].text, '00:00:00 | 1904-01-02')

    def test_too_many_rows_are_named(self):
        got = self.read(xlsx(('Long', ''.join(f'<row><c><v>{n}</v></c></row>' for n in range(office.ROWS + 5))), ('Next', '<row><c><v>7</v></c></row>')), '.xlsx')
        self.assertEqual((got.pages[0].text.count('\n') + 1, got.pages[1].text, got.gaps()), (office.ROWS, '', ['Only the first 20,000 rows were read.']))

    def test_text(self):
        for raw, want in (('Grüße\r\nzwei'.encode(), 'Grüße\nzwei'), ('\ufeffname,price\noar,12'.encode(), 'name,price\noar,12'), ('Grüße'.encode('utf-16'), 'Grüße'), (b'# Title\n\n- one', '# Title\n\n- one')):
            with self.subTest(want):
                got = self.read(raw, '.csv')
                self.assertEqual((got.text(), got.gaps()), (want, []))
        got = self.read('Preis 5 €, Grüße'.encode('cp1252'), '.txt')
        self.assertEqual((got.text(), got.gaps()), ('Preis 5 €, Grüße', [files.NOTES['encoding']]))

    def test_text_of_a_pc_that_is_not_western(self):
        """Without Unicode, what this PC writes counts; what cannot be that is Western."""
        for code, text in (('cp1251', 'Товар;Цена;Срок'), ('cp1250', 'Zażółć gęślą jaźń'), ('cp1253', 'Τιμή;Όνομα'), ('cp1255', 'מחיר'), ('cp932', '日本語、価格'), ('cp936', '价格;名称')):
            with self.subTest(code), unittest.mock.patch.object(reader.locale, 'getencoding', return_value=code):
                out = io.BytesIO(); self.assertEqual(reader.plain(text.encode(code), reader.Out(out)), ['encoding']); self.assertEqual(json.loads(out.getvalue().splitlines()[1])['text'], text)
        for code in ('cp932', 'utf-8', 'cp99999'):
            with self.subTest(code), unittest.mock.patch.object(reader.locale, 'getencoding', return_value=code):
                out = io.BytesIO(); reader.plain('Preis 5 €, Grüße'.encode('cp1252'), reader.Out(out)); self.assertEqual(json.loads(out.getvalue().splitlines()[1])['text'], 'Preis 5 €, Grüße')

    def test_a_long_text_is_cut_and_that_is_said(self):
        got = self.read(b'word ' * 1_000_000, '.txt')
        self.assertEqual((len(got.text()), got.gaps()), (4_000_000, ['Cut, because the file has too much text.']))

    def test_picture(self):
        got = self.read((SAMPLES / 'receipt.png').read_bytes(), '.png')
        self.assertEqual((got.text(), got.seen()), ('Seen in the picture', 'The text was recognized in a picture, so letters and numbers may be wrong.'))

    def test_a_scan_between_pages_with_text(self):
        got = self.read((SAMPLES / 'mixed.pdf').read_bytes(), '.pdf')
        self.assertEqual(got.text(), 'Page 1: Lease of the boathouse, page one\nThe rent is 1,250 euros a month\nIt is due on the third day\nPage 2: Recognised 2\nPage 3: Page three: the lease ends on 30 June 2027')
        self.assertEqual((got.gaps(), got.seen()), ([], 'The text of page 2 was recognized in a picture, so letters and numbers may be wrong.'))

    def stamped(self, text):
        """Page 2 of the mixed file with a line of its own text over its picture."""
        w, out = pypdf.PdfWriter(clone_from=str(SAMPLES / 'mixed.pdf')), io.BytesIO()
        page = w.pages[1]
        page['/Resources'][pypdf.generic.NameObject('/Font')] = w.pages[0]['/Resources']['/Font']
        data = page.get_contents().get_data() + b' BT /F1 14 Tf 60 760 Td (' + text + b') Tj ET'
        page[pypdf.generic.NameObject('/Contents')] = w._add_object(pypdf.generic.StreamObject())
        page['/Contents'].set_data(data)
        w.write(out)
        return out.getvalue()

    def test_a_scan_with_a_stamp_is_read_both_ways(self):
        got = self.read(self.stamped(b'Copy 0041'), '.pdf')
        self.assertEqual((got.pages[1].text, got.pages[1].seen, got.gaps()), ('Copy 0041\nRecognised 2', True, []))
        self.assertEqual(self.read(self.stamped(b'RECOGNISED 2'), '.pdf').pages[1].text, 'Recognised 2')   # Windows had seen the stamp, too
        got = self.read(self.stamped(b'Copy 0041'), '.pdf', 'fail')
        self.assertEqual((got.pages[1].text, got.gaps()), ('Copy 0041', ['Page 2: a picture on it could not be read.']))
        got = self.read(self.stamped(b'A page with a line of text that is long enough to stand for itself'), '.pdf')
        self.assertEqual((got.pages[1].seen, got.gaps()), (False, ['Pictures in the file were not read.']))

    def test_every_page_that_was_not_read_is_named(self):
        for how, more, want in (('blank', {}, ['Page 2: no readable text was found.']), ('fail', {}, ['Page 2: could not be read.']), ('pictures', dict(scans=1), ['Pages 2-3: a picture, and text recognition stops after 1 pages of a file.']),
                                ('pictures', dict(pages=2), ['Only the first 2 of 3 pages were read.']), ('crash', {}, ['Pages 2-3: not read, because the file broke the program that reads it.']),
                                ('lie', {}, ['Pages 2-3: not read, because the file broke the program that reads it.']), ('hang', dict(seconds=1.5), ['Pages 2-3: not read, because reading took too long.'])):
            with self.subTest(how, **more):
                got = self.read(blank(), '.pdf', how, **more)
                self.assertEqual(got.gaps(), want)
                self.assertTrue(got.text().startswith('Page 1: Recognised 1'))

    def test_pages_with_text_outlive_a_crash(self):
        """Recognition breaks the reader at page 2. Page 3 has a text of its own, and a second reader without recognition reads it."""
        raw = (SAMPLES / 'mixed.pdf').read_bytes()
        got = self.read(raw, '.pdf', 'crash')
        self.assertEqual((got.gaps(), len(got.pages), len(Loose.began)), (['Page 2: not read, because the file broke the program that reads it.'], 3, 2))
        self.assertIn('lease ends', got.pages[2].text)
        got = self.read(self.stamped(b'Copy 0041'), '.pdf', 'crash')
        self.assertEqual((got.pages[1].text, got.gaps()), ('Copy 0041', ['Page 2: a picture on it could not be read.']))
        for how, more in (('lie', {}), ('pictures', {}), ('hang', dict(seconds=1.5)), ('crash', dict(scans=0))):   # only a crash, and only when recognition can have been the reason
            with self.subTest(how):
                Loose.began.clear(); self.read(raw, '.pdf', how, **more); self.assertEqual(len(Loose.began), 1)

    def test_the_second_reader_has_only_the_time_that_is_left(self):
        began = time.monotonic()
        got = self.read((SAMPLES / 'mixed.pdf').read_bytes(), '.pdf', 'slow', seconds=3.5)
        self.assertLess(time.monotonic() - began, 4.5)
        self.assertEqual((len(Loose.began), got.gaps()), (2, ['Pages 2-3: not read, because reading took too long.']))
        self.assertTrue(all(run.poll() is not None for run in Loose.began))

    def test_stop_during_the_second_reader(self):
        Loose.how, reader, said = 'slow', files.Reader(), []
        def run():
            try: reader.read((SAMPLES / 'mixed.pdf').read_bytes(), '.pdf')
            except engine.Stopped: said.append('stopped')
        t = threading.Thread(target=run); t.start()
        while len(Loose.began) < 2 and t.is_alive(): time.sleep(.01)
        reader.stop(); t.join(10)
        self.assertEqual((said, len(Loose.began)), (['stopped'], 2))
        self.assertTrue(all(run.poll() is not None for run in Loose.began))

    def test_no_language(self):
        said = files.LANGUAGE
        self.assertEqual(self.read((SAMPLES / 'mixed.pdf').read_bytes(), '.pdf', 'language').gaps(), [f'Page 2: a picture. {said}.'])
        self.assertEqual(self.read(blank(), '.pdf', 'language').gaps(), [f'Pages 1-3: a picture. {said}.'])
        self.refused('language', (SAMPLES / 'receipt.png').read_bytes(), '.png', 'language')


class Hostile(Reading):
    def test_broken(self):
        for raw, ext, code in ((LETTER[:len(LETTER) // 2], '.docx', 'damaged'), (LETTER.replace(b'PK\x01\x02', b'PK\x01\x03', 1), '.docx', 'damaged'), (docx('<w:p>'), '.docx', 'damaged'), (pack({'word/other.xml': '<x/>'}), '.docx', 'damaged'),
                               (LETTER, '.xlsx', 'unlike'), (pack({'a.txt': '<x/>'}), '.docx', 'unlike'), (xlsx(('A', '<row><c t="s"><v>5</v></c></row>')), '.xlsx', 'damaged'), (xlsx(('A', '<row><c><v>nine</v></c></row>')), '.xlsx', 'damaged'),
                               (b'MZ\x90\0\x03\0', '.txt', 'binary'), (b'\x89PNG\r\n\x1a\n\0\0\0\r', '.md', 'binary')):
            with self.subTest(ext=ext, code=code): self.refused(code, raw, ext)

    def test_changed_bytes(self):
        """A flipped byte anywhere gives the text or a refusal, never anything else."""
        for raw, ext in ((LETTER, '.docx'), (BOOK, '.xlsx')):
            for at in range(0, len(raw), len(raw) // 25):
                with self.subTest(ext=ext, at=at):
                    try: self.read(raw[:at] + bytes([raw[at] ^ 0x55]) + raw[at + 1:], ext)
                    except files.Refused as e: self.assertNotEqual(str(e), files.REFUSED['broken'])

    def test_entities_are_refused(self):
        bomb = '<?xml version="1.0"?><!DOCTYPE d [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">]><w:document %s><w:body><w:p><w:r><w:t>&b;</w:t></w:r></w:p></w:body></w:document>' % W
        fetch = '<?xml version="1.0"?><!DOCTYPE d [<!ENTITY a SYSTEM "file:///etc/hosts">]><w:document %s><w:body><w:p><w:r><w:t>&a;</w:t></w:r></w:p></w:body></w:document>' % W
        for text in (bomb, fetch): self.refused('damaged', pack({'word/document.xml': text}), '.docx')

    def test_huge_inside(self):
        zeros = io.BytesIO()
        with zipfile.ZipFile(zeros, 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr('[Content_Types].xml', '<Types/>')
            with z.open('word/document.xml', 'w') as f:
                for _ in range(200): f.write(bytes(1_000_000))
        self.assertLess(len(zeros.getvalue()), 1_000_000)
        self.refused('large', zeros.getvalue(), '.docx')
        lie = bytearray(LETTER)   # a part that is larger than the list of the file says
        at = lie.index(b'PK\x01\x02', lie.index(b'PK\x01\x02') + 1)
        struct.pack_into('<I', lie, at + 24, 10)
        self.refused('damaged', bytes(lie), '.docx')
        self.refused('large', pack({f'word/{n}.xml': '<x/>' for n in range(5001)}), '.docx')

    def test_a_pdf(self):
        raw = (SAMPLES / 'mixed.pdf').read_bytes()
        self.refused('locked', (SAMPLES / 'locked.pdf').read_bytes(), '.pdf')
        self.refused('damaged', b'%PDF-1.7\n' + b'nothing ' * 99, '.pdf')
        for at in range(0, len(raw), len(raw) // 25):   # a flipped byte
            with self.subTest(at=at):
                try: self.read(raw[:at] + bytes([raw[at] ^ 0x55]) + raw[at + 1:], '.pdf')
                except files.Refused as e: self.assertNotEqual(str(e), files.REFUSED['broken'])
        def round(w):   # pages that lead back to themselves
            w._pages.get_object()[pypdf.generic.NameObject('/Kids')].append(w._pages)
        try: self.read(blank(change=round), '.pdf', seconds=20)
        except files.Refused as e: self.assertIn(str(e), (files.REFUSED['damaged'], files.REFUSED['time'], files.REFUSED['large']))

    def test_deeply_nested(self):
        self.refused('deep', docx('<w:sdt>' * 100_000 + '</w:sdt>' * 100_000), '.docx')
        self.refused('deep', xlsx(('A', '<row>' * 1000 + '</row>' * 1000)), '.xlsx')

    def test_a_locked_archive(self):
        raw = bytearray(LETTER)
        at = raw.index(b'PK\x01\x02')
        raw[at + 8] |= 1
        self.refused('locked', bytes(raw), '.docx')

    def test_one_that_is_not_in_the_container_gets_nothing(self):
        began = time.monotonic()
        with self.assertRaises(files.Refused) as e: self.read(b'x', '.txt', 'outside', seconds=30)
        self.assertEqual(str(e.exception), files.NOT_MADE)   # it did not say that it is inside, so it did not get the file
        self.assertLess(time.monotonic() - began, 10)

    def test_stop(self):
        Loose.how, reader, said = 'hang', files.Reader(), []
        def run():
            try: reader.read((SAMPLES / 'mixed.pdf').read_bytes(), '.pdf')
            except engine.Stopped: said.append('stopped')
        t = threading.Thread(target=run); t.start()
        time.sleep(1)
        reader.stop()
        t.join(10)
        self.assertEqual(said, ['stopped'])
        self.assertIsNotNone(Loose.began[-1].poll())
        with self.assertRaises(engine.Stopped): reader.read(b'x', '.txt')   # stopped before it began

    def test_other_words_in_the_pipe(self): self.assertEqual(self.read(b'fine', '.txt', 'noise').text(), 'fine')


class Coming(unittest.TestCase):
    """What may come in at all, by name, size and first bytes."""
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)

    def test_refused(self):
        for name, raw, want in (('a.exe', b'MZ', 'EXE files cannot be attached.'), ('plain', b'x', 'These files cannot be attached.'), ('a.doc', b'\xd0\xcf', 'This is an older Office format. Save it as DOCX and attach that.'),
                                ('a.mp3', b'ID3', 'Sound and video cannot be attached on Windows yet.'), ('a.txt', b'', 'This file is empty.'), ('a.png', b'GIF89a', 'The contents do not match a PNG file.'),
                                ('a.webp', b'RIFF\0\0\0\0WAVE', 'The contents do not match a WEBP file.'), ('a.pdf', LETTER, 'The contents do not match a PDF file.'), ('a.docx', b'%PDF-1.4', 'The contents do not match a DOCX file.'),
                                ('a.docx', b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1....', 'This document needs a password or is in an older Office format. Save an unprotected DOCX copy and attach that.')):
            with self.subTest(name, want=want):
                with self.assertRaises(files.Refused) as e: files.keep(name, raw)
                self.assertEqual(str(e.exception), want)
                self.assertFalse([*files.DRAFTS.glob('*')])
        with self.assertRaisesRegex(files.Refused, '50 MB'): files.fits('a.txt', files.BIGGEST + 1)

    def test_a_long_name_keeps_its_ending(self):
        """Windows allows 255 characters in a name, and the ending says what kind of file it is."""
        name = files.clean('C:\\made up\\' + 'Letter to the housing office ' * 7 + '.PDF')
        self.assertEqual((len(name), name[-4:], files.fits(name, 5)), (160, '.PDF', '.pdf'))
        self.assertEqual(files.clean('a.' + 'b' * 300), 'a.' + 'b' * 158)   # that is no ending
        self.assertEqual(files.clean(' .pdf'), '.pdf')

    def test_kept(self):
        card = files.keep('..\\..\\Mara\u202e/ Le\ntter .DOCX', LETTER)
        self.assertEqual({k: card[k] for k in ('name', 'kind', 'ext', 'size', 'mime')}, dict(name='Le tter .DOCX', kind='office', ext='.docx', size=len(LETTER), mime='application/zip'))
        self.assertEqual((files.DRAFTS / card['file']).read_bytes(), LETTER)
        for name in ('mixed.pdf', 'receipt.png'): self.assertEqual(files.keep(name, (SAMPLES / name).read_bytes())['file'][32:], pathlib.Path(name).suffix)


class Words(unittest.TestCase):
    def test_east(self): self.assertEqual(ocr.joined(['東 京 都 に 行 く', ' Room 7 東 京', '']), '東京都に行く\nRoom 7 東京')
    def test_spans(self): self.assertEqual(files.spans([1, 2, 3, 7, 9, 10]), '1-3, 7, 9-10')
    def test_a_thing_without_a_name_is_held(self):
        """Pages gives Windows a stream that nothing else holds. With made-up objects in the form of Windows' own: it is there until the call is over, and gone afterwards."""
        P, U, seen = ctypes.c_void_p, ctypes.c_uint32, []
        class Made:
            def __init__(self, **slots):
                self.uses = 1
                def ask(this, name, out): self.uses += 1; ctypes.cast(out, ctypes.POINTER(P))[0] = this; return 0
                def leave(this): self.uses -= 1; return self.uses
                self.calls = {0: ctypes.CFUNCTYPE(ctypes.c_long, P, P, P)(ask), 2: ctypes.CFUNCTYPE(ctypes.c_ulong, P)(leave)} | {int(n[1:]): f for n, f in slots.items()}
                self.table = (P * 12)(*(ctypes.cast(self.calls[n], P) if n in self.calls else None for n in range(12)))
                self.head = P(ctypes.addressof(self.table))
            def at(self): return P(ctypes.addressof(self.head))
        def puts(kind, value): return ctypes.CFUNCTYPE(ctypes.c_long, P, P)(lambda this, out: (ctypes.cast(out, ctypes.POINTER(kind)).__setitem__(0, value), 0)[1])
        source, document = Made(), Made(_7=puts(U, 3))
        run = Made(_7=puts(ctypes.c_int, 1), _8=puts(P, document.at().value))
        def load(this, given, out): seen.append((given == source.at().value, source.uses)); ctypes.cast(out, ctypes.POINTER(P))[0] = run.at().value; return 0
        maker = Made(_8=ctypes.CFUNCTYPE(ctypes.c_long, P, P, P)(load))
        with unittest.mock.patch.multiple(ocr, create=True, P=P, U=U, factory=lambda name, face: ocr.Thing(maker.at(), face), stream=lambda raw: ocr.Thing(source.at(), 'IRandomAccessStream')), \
             unittest.mock.patch.object(ctypes, 'WINFUNCTYPE', ctypes.CFUNCTYPE, create=True):
            pages = ocr.Pages(b'made up', None)
            self.assertEqual((pages.count, seen, source.uses), (3, [(True, 1)], 0))
            del pages
        self.assertEqual((document.uses, maker.uses), (0, 0))

    def test_scaled(self): self.assertEqual((ocr.scaled(800, 600, 2600), ocr.scaled(8000, 10, 2000)), ((800, 600), (2000, 2)))


HOSTED = sys.platform == 'win32' and os.environ.get('GITHUB_ACTIONS') == 'true' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'


@unittest.skipUnless(sys.platform == 'win32', 'asks Windows itself')
class Places(unittest.TestCase):
    def test_the_numbers_are_those_of_windows(self):
        """ocr.py calls Windows by the place of each method. Windows' own description has to name every interface, its identifier and each method at that place."""
        where = dict(IAsy='Windows.Foundation', IOcr='Windows.Media.Ocr', IPdf='Windows.Data.Pdf', IBit='Windows.Graphics.Imaging', IRan='Windows.Storage.Streams')
        names = {f'{where[n[:4]]}.{n}': n for n in ocr.FACES}
        rows, said = described(*names)
        self.assertEqual(rows.keys(), names.keys(), said)
        for full, (iid, places) in ((f, ocr.FACES[n]) for f, n in names.items()):
            guid, methods = rows[full]
            with self.subTest(full, windows=methods or 'does not describe it'):
                if iid: self.assertEqual(guid.lower(), iid)
                for method, place in places.items(): self.assertEqual(dict(enumerate(methods.split(), 6)).get(place), method)


def described(*names):
    """{interface: (identifier, methods in their order)} as Windows describes them, and all that was said."""
    said = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', str(ROOT / 'tests' / 'places.ps1'), *names], capture_output=True, text=True, timeout=120)
    return {r[0]: r[1:] for l in said.stdout.splitlines() if len(r := [x.strip() for x in l.split('|')]) == 3}, said.stdout + said.stderr


def note(*words):
    """For the log only. Nothing here decides whether a test passes."""
    for line in ' '.join(map(str, words)).splitlines(): print('  reader ', line, flush=True)


def noted(do):
    """An error in what is only for the log is a line in the log."""
    @functools.wraps(do)
    def safe(*a, **more):
        try: return do(*a, **more)
        except Exception as e: note('could not be looked at:', type(e).__name__, e)
    return safe


class Ear:
    """What a program in the container says, passed on as it is. What the app does not show is kept for the log: lines that are not ours, such as an error of Python, and what was not read."""
    def __init__(self, source, over): self.source, self.over, self.count, self.odd = source, over, 0, []

    def heard(self, line):
        self.count += 1
        if len(self.odd) < 40 and (not line.startswith(b'{') or b'"refused"' in line or b'"missing": "' in line and b'"missing": ""' not in line): self.odd.append(line[:400].decode('utf-8', 'replace').rstrip())

    def end(self):
        over, self.over = self.over, None
        if over: over(self)

    def readline(self, most):
        line = self.source.readline(most)
        self.heard(line) if line else self.end()
        return line

    def read(self):
        raw = self.source.read()
        for line in raw.splitlines(): self.heard(line)
        self.end()
        return raw

    def close(self): self.end(); self.source.close()


def told(test):
    """After a failure with a picture or a PDF, looks once for the cause."""
    @functools.wraps(test)
    def do(self):
        try: test(self)
        except BaseException as e:
            self.look()
            for line in self.ends + type(self).looked: e.add_note(line)
            raise
    return do


@unittest.skipUnless(HOSTED, 'makes a container of Windows, only on a machine of GitHub')
class Windows(unittest.TestCase):
    """The real thing: the reader of the built app in its container, with the recognition of Windows. On GitHub's machine nothing of it is ever skipped.
    The app is the one whose Python runs these tests. Its folder is what the container is opened to, and what is started there comes from it.
    The log gets time, memory and exit code of every reader, what it said besides, and after a failure what look.py finds."""
    maxDiff, looked = None, []
    @classmethod
    def setUpClass(cls):
        cls.app = pathlib.Path(sys.executable).resolve().parent.parent
        if not (cls.app / 'service' / 'reader.py').is_file(): raise AssertionError('These tests need the Python of the built app')
        own, built = ({p.name: p.read_bytes() for p in (at / 'service').glob('*.py')} for at in (ROOT, cls.app))
        if own != built: raise AssertionError(f'The app was built from other files: {sorted(n for n in own | built if own.get(n) != built.get(n))}')   # the half outside of the container is run from the sources

    def setUp(self):
        import container
        self.started, self.ends, real, place = [], [], container.Process, files.place
        def shown(do):   # an error on the way to the container; the app keeps only its kind
            try: return do()
            except Exception: note(f'{self._testMethodName}: could not be started'); note(traceback.format_exc()); raise
        def process(arguments, env, cwd, box, job, **by_name):
            self.started.append(arguments)
            at, p = time.perf_counter(), shown(lambda: real(arguments, env, cwd, box, job, **by_name))
            p.stdout = Ear(p.stdout, lambda ear: self.ended(ear, p, job, at))
            return p
        for thing, name, new in ((files, 'APP', self.app), (guard, 'APP', self.app), (files, 'ready', None), (files, 'place', lambda: shown(place)), (container, 'Process', process)):
            patch = unittest.mock.patch.object(thing, name, new)
            patch.start(); self.addCleanup(patch.stop)

    def words(self, text): return ' '.join(text.lower().split())

    @noted
    def ended(self, ear, p, job, at):
        import container
        limits, code = container.Limits(), p.wait(2)
        known = container.kernel.QueryInformationJobObject(container.w.HANDLE(job), 9, ctypes.byref(limits), ctypes.sizeof(limits), None)   # no longer when it was ended by us
        self.ends.append(f'{self._testMethodName}: {time.perf_counter() - at:.2f} s, most memory {f"{limits.memory[3] / 1e6:.0f} MB" if known else "not known"}, exit code {"none" if code is None else hex(code)}, {ear.count} lines')
        note(self.ends[-1])
        for line in ear.odd: note('   ', ascii(line))

    @noted
    def look(self):
        """The same steps with all fences, with none, and in between. Each has twenty seconds at most, and all this happens once."""
        if type(self).looked: return
        type(self).looked = ['Each step is in the log. The last ones at each place:']
        import container
        full = {'Windows.Media.Ocr.IOcrEngineStatics', 'Windows.Media.Ocr.IOcrEngine', 'Windows.Globalization.ILanguage'}
        rows, said = described(*full)
        if rows.keys() != full: note('what Windows says of its interfaces:', said)
        places = {n.rsplit('.', 1)[1]: {m: at for at, m in enumerate(rows.get(n, ('', ''))[1].split(), 6)} for n in full}
        person = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', "[Environment]::OSVersion.VersionString; 'languages of the person: ' + ((Get-WinUserLanguageList).LanguageTag -join ' ')"], capture_output=True, text=True, timeout=60)
        note(person.stdout + person.stderr)
        given = [(p.name, p.read_bytes()) for p in (SAMPLES / 'receipt.png', SAMPLES / 'mixed.pdf')]
        box, env = files.place()
        for name, inside, limit, alone, variables in (('as the reader', box, files.MEMORY, True, env), ('outside', None, 0, False, dict(os.environ)), ('outside, with the few variables of the reader', None, 0, False, env),
                                                      ('in the container only', box, 0, False, env), ('in the container with the limit for memory', box, files.MEMORY, False, env)): self.steps(name, inside, limit, alone, variables, places, given)

    @noted
    def steps(self, name, box, limit, alone, env, places, given):
        import container
        note(f'--- {name}')
        job = container.job(limit)
        clock = threading.Timer(20, container.kernel.CloseHandle, [job])   # ends it
        p = container.Process([sys.executable, '-I', '-S', '-B', '-X', 'utf8', '-c', (ROOT / 'tests' / 'look.py').read_text('utf-8'), str(self.app / 'service')], env, self.app / 'service', box, job, alone=alone)
        clock.start()
        try:
            with contextlib.suppress(OSError):
                p.stdin.write(json.dumps(dict(places=places, files=[(n, len(raw)) for n, raw in given])).encode() + b'\n' + b''.join(raw for _, raw in given))
                p.stdin.close()
            said, code = p.stdout.source.read().decode('utf-8', 'replace'), p.wait(2)
            code = 'none' if code is None else hex(code)
            note(said)
            note('exit code', code)
            type(self).looked.append(f'  {name}: exit code {code}, ' + ' / '.join(l.strip()[:160] for l in said.splitlines() if ' ms ' in l and 'Traceback' not in l)[-400:])
        finally:
            p.stdout.over = None
            if clock.is_alive(): clock.cancel(); container.kernel.CloseHandle(job)
            p.wait(10); p.stdout.close(); container.kernel.CloseHandle(p.handle)

    def test_documents(self):
        self.assertEqual(files.Reader().read(LETTER, '.docx').text(), LETTER_TEXT)
        self.assertEqual([(p.name, p.text) for p in files.Reader().read(BOOK, '.xlsx').pages], BOOK_PAGES)
        for program, *_, script in self.started: self.assertEqual((pathlib.Path(program).resolve(), pathlib.Path(script)), (self.app / 'runtime' / 'python.exe', self.app / 'service' / 'reader.py'))
        self.assertEqual(len(self.started), 2)

    @told
    def test_a_scanned_page_between_others(self):
        got = files.Reader().read((SAMPLES / 'mixed.pdf').read_bytes(), '.pdf')
        self.assertEqual((got.unit, got.total, got.gaps(), [p.seen for p in got.pages]), ('Page', 3, [], [False, True, False]))
        for page, want in zip(got.pages, ('the rent is 1,250 euros a month', 'the storage fee is 418 euros', 'the lease ends on 30 june 2027')): self.assertIn(want, self.words(page.text))

    @told
    def test_a_picture(self):
        got = files.Reader().read((SAMPLES / 'receipt.png').read_bytes(), '.png')
        for want in ('60417', 'lantern', '86 euros'): self.assertIn(want, self.words(got.text()))

    @told
    def test_a_locked_file(self):
        with self.assertRaises(files.Refused) as e: files.Reader().read((SAMPLES / 'locked.pdf').read_bytes(), '.pdf')
        self.assertEqual(str(e.exception), files.REFUSED['locked'])

    @told
    def test_a_broken_picture(self):
        """Windows opens one that is cut off and shows nothing. The person has to hear that it is damaged, not that there is no text in it."""
        with self.assertRaises(files.Refused) as e: self.fail(repr(files.Reader().read((SAMPLES / 'receipt.png').read_bytes()[:60], '.png')))
        self.assertEqual(str(e.exception), files.REFUSED['picture'])

    def tries(self, code):
        """What a program says that runs exactly where the reader does."""
        import container
        run = files.Fenced.__new__(files.Fenced)
        (run.box, env), run.lock, run.job = files.place(), threading.Lock(), container.job(files.MEMORY)
        p = container.Process([sys.executable, '-I', '-S', '-B', '-X', 'utf8', '-c', code], env, self.app / 'service', run.box, run.job, alone=True)
        try:
            p.stdin.close()
            return p.stdout.read().decode('utf-8', 'replace').split()
        finally: run.end(); p.wait(10); p.stdout.close(); container.kernel.CloseHandle(p.handle)

    def test_what_a_file_that_takes_over_the_reader_can_do(self):
        with tempfile.TemporaryDirectory() as t:
            secret = pathlib.Path(t).resolve() / 'secret.txt'
            secret.write_text('x')
            said = self.tries(f"""
import socket, subprocess, sys
def can(name, do):
    try: do(); print(name, 'yes')
    except OSError as e: print(name, 'no')
can('read', lambda: open({str(secret)!r}).read())
can('write', lambda: open({str(secret.parent / 'new.txt')!r}, 'w'))
can('app', lambda: open({str(self.app / 'service' / 'x.txt')!r}, 'w'))
can('net', lambda: socket.create_connection(('1.1.1.1', 443), 5))
can('start', lambda: subprocess.run([sys.executable, '-B', '-c', '']))
""")
        self.assertEqual(said, 'read no write no app no net no start no'.split())

    def test_memory(self):
        """More than it may take is refused inside, and the app goes on."""
        said = self.tries(f"""
held = []
try:
    for n in range(100): held.append(bytearray({files.MEMORY // 20}))
except MemoryError: pass
print(len(held))
""")
        self.assertEqual(len(said), 1, said)
        self.assertTrue(5 < int(said[0]) < 20, said)
        long = xlsx(('Long', ''.join(f'<row><c><v>{n}</v></c></row>' for n in range(3_000_000))))   # 80 MB unpacked
        self.assertEqual(files.Reader().read(long, '.xlsx').gaps(), ['Only the first 20,000 rows were read.'])
        with unittest.mock.patch.object(files, 'MEMORY', 60_000_000):
            self.assertEqual(files.Reader().read(b'little', '.txt').text(), 'little')
            with self.assertRaises(files.Refused) as e: files.Reader().read(long, '.xlsx')
        self.assertIn(str(e.exception), (files.REFUSED['large'], files.REFUSED['broken']))   # not because there was no container


if __name__ == '__main__': unittest.main()
