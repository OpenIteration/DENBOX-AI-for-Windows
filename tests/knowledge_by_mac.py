"""Makes the reference of tests/test_knowledge.py with the code of DENBOX AI for Mac:   python -B -X utf8 tests/knowledge_by_mac.py <folder with the Mac source>

knowledge_by_mac.zip is a data folder `knowledge` in which knowledge.py of that source has added made-up documents. knowledge_by_mac.json is what it says about
them: the passages with their pages, the notes, and the hits of questions, best first. The search by meaning is switched off for it, because it needs a model of macOS.
The Mac needs pypdf, defusedxml and openpyxl for this, which its app has. To be made again only when the Mac's files in upstream/ change."""
import io, json, os, pathlib, runpy, sys, tempfile, types, zipfile

HERE = pathlib.Path(__file__).resolve().parent
QUESTIONS = ['What is the rent?', 'How much rent do we pay in euros a month?', 'when does the lease end', 'blue pot', 'Where is the key to the boathouse?', 'Heron', 'boats', 'Who repairs the engine of the Heron?', 'KOMPOST', 'Straße', 'strasse',
             'Café Zürich', 'cafe zurich', 'invoice 4711', '1,250', '86', 'lantern', 'lanterns and oars', 'What did Mara promise about the painting?', 'insurance claim deadline', 'is it the of', '', '"quoted" AND (NOT x) *', 'nowhere-to-be-found', 'リンゴ',
             'the harbour master', 'winter storage costs', 'Slide about safety', 'life jackets for children', 'paint colour number 17']


def documents():
    """[(file name, bytes)]"""
    sys.path.insert(0, str(HERE))
    import pypdf, test_files as made
    lease, out = pypdf.PdfWriter(), io.BytesIO()
    for n in (0, 2): lease.add_page(pypdf.PdfReader(HERE / 'files' / 'mixed.pdf').pages[n])
    lease.write(out)
    minutes = ('# Minutes of the boat club\n\n' + '\n\n'.join(f'{n}. {t}' for n, t in enumerate((
        'The harbour master asked for the insurance papers. The deadline for the claim is 14 March.', 'Mara promised to finish the painting of the Heron before Easter. She needs paint colour number 17.',
        'Winter storage costs 340 euros for each boat. ' + 'The shed is dry and has a lock. ' * 30, 'The engine of the Heron is repaired by Jonas. Invoice 4711 is still open.',
        'Children wear life jackets on every trip.\nNobody goes out alone after dark.'), 1)) + '\n\nNext meeting: Café Zürich, Bahnhofstraße 3.\n').encode()
    german = 'Der Kompost liegt hinter dem Schuppen in der Straße am See.\nIm Café Zürich hängt der Schlüssel.\n'.encode('utf-16')
    log = '\n'.join(f'Line {n}: the boat {("Heron", "Swift", "Tern")[n % 3]} was seen near buoy {n}.' for n in range(1, 400)).encode()
    return [('Lease.pdf', out.getvalue()), ('Letter.docx', made.LETTER), ('Boats.xlsx', made.BOOK), ('Minutes.md', minutes), ('Garten.txt', german), ('log.txt', log),
            ('stock.csv', 'name,count,price\nlantern,3,"12,50"\noar,12,8\nlife jacket for children,6,31\n'.encode()),
            ('Safety.pptx', made.pptx(made.slide('Safety on the water', 'Life jackets for everybody'), made.slide(), made.slide('Who to call', 'The harbour master, 0400 86')))]


def told(know, db):
    """What the reference holds, read from a database of Knowledge."""
    say = lambda hits: [[p['name'], p['page'], p['n'], p['words'], know.place(p)] for p in hits]
    ids = {n: i for i, n in db.execute('select id,name from docs')}
    return dict(docs={d['name']: [d['pages'], d['passages'], d['bytes'], d['note']] for d in know.listing(db)['docs']},
                passages={n: [list(r) for r in db.execute('select page,n,text from chunks where doc=? order by page,n', (i,))] for n, i in sorted(ids.items())},
                hits={q: say(know.search(db, q)) for q in QUESTIONS}, some={q: say(know.search(db, q, docs=[ids['Minutes.md'], ids['Letter.docx']])) for q in QUESTIONS})


if __name__ == '__main__':
    source, meaning = pathlib.Path(sys.argv[1]).resolve(), sys.argv[2:] == ['--meaning']   # the second only shows; it writes nothing
    given, work = documents(), pathlib.Path(tempfile.mkdtemp())
    os.chdir(source)
    know, reader = (types.SimpleNamespace(**runpy.run_path(str(source / n))) for n in ('knowledge.py', 'caseingest.py'))
    if not meaning: know._model[:] = [None]
    os.chdir(work)
    db = know.connect()
    for name, raw in given: (work / name).write_bytes(raw); know.add(db, work / name, name, reader)
    said = told(know, db)
    db.close()
    if meaning: print(json.dumps(said, ensure_ascii=False)); sys.exit()
    (HERE / 'knowledge_by_mac.json').write_text(json.dumps(said, ensure_ascii=False, indent=1) + '\n', 'utf-8', newline='\n')
    with zipfile.ZipFile(HERE / 'knowledge_by_mac.zip', 'w', zipfile.ZIP_DEFLATED) as z:
        for p in sorted((work / 'knowledge').rglob('*')):
            if p.is_file(): z.write(p, p.relative_to(work))
        for name, raw in given: z.writestr('given/' + name, raw)
