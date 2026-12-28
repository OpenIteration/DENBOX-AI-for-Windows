"""Storage for the legal case workspaces of DENBOX AI.

Standard library only, so the same file runs under the app interpreter and the
model interpreter. Everything lives in ./cases: one SQLite file plus an
`originals` folder per case holding read-only copies of what was imported.

Rules this module enforces:
- An imported original is copied once, hashed, made read-only and never rewritten.
- Text is stored per page and paragraph so every later claim can point at a passage.
- A "fact" is only stored together with a verbatim quote found in its passage, in whole sentences. Its date, place and person
  are kept only as they stand in this quote.
"""
import hashlib, json, os, re, runpy, shutil, sqlite3, time, unicodedata
from pathlib import Path

ROOT = Path('cases')
NAMED, after = (runpy.run_path(str(Path(__file__).with_name('own.py')))[k] for k in ('name', 'after'))   # which file names are the app's own; the next number
EXTRACTOR = 'facts-v2'
RETRIEVED = 'Legal authority (regulation, retrieved)'   # written by authority.py alone, when it has fetched the text itself
KINDS = ('Applicant declaration', 'Witness declaration', 'Declaration (author unknown)', 'Medical record', 'Police report', 'Immigration form', 'Immigration notice',
         'Country-condition report', 'Court or legal paper', 'Correspondence', 'Uncategorized')   # what an imported paper can be
FACT_TYPES = ('incident', 'threat', 'injury', 'identity', 'date', 'relationship', 'political',
              'religious', 'travel', 'official_response', 'other')

SCHEMA = """
create table if not exists cases(id integer primary key, name text unique not null, created real);
create table if not exists documents(id integer primary key, case_id integer not null, label text,
  filename text, sha256 text, bytes integer, category text, pages integer, added real, stored text,
  note text default '', facts_version text default '', unique(case_id, sha256));
create table if not exists passages(id integer primary key, doc_id integer not null, page integer,
  para integer, text text);
create index if not exists passages_by_doc on passages(doc_id, page, para);
create virtual table if not exists passage_index using fts5(text, content='passages', content_rowid='id');
create table if not exists facts(id integer primary key, case_id integer, doc_id integer,
  passage_id integer, quote text, type text, date text, place text, actor text, summary text,
  extractor text);
create table if not exists analyses(id integer primary key, case_id integer, kind text, created real,
  input_hash text, result text);
create table if not exists settings(case_id integer, key text, value text, primary key(case_id, key));
create table if not exists audit(id integer primary key, case_id integer, at real, event text, detail text);
"""

CATEGORY_HINTS = (
    ('Immigration form', r'\bi-?589\b|\bform i-\d+|application for asylum'),
    ('Immigration notice', r'\breceipt notice\b|\bnotice of action\b|\bi-797\b|notice to appear|biometrics'),
    ('Witness declaration', r'witness (statement|declaration)|(statement|declaration|affidavit) of (the |a )?witness|i witnessed'),
    ('Declaration (author unknown)', r'\b(declaration|affidavit) of\b|\bi saw\b'),
    ('Medical record', r'\bmedical\b|\bhospital\b|\bclinic\b|\bdiagnos|\bdischarge\b|\bphysician\b|\bx-ray\b'),
    ('Police report', r'\bpolice\b|first information report|\bfir\b|incident report'),
    ('Country-condition report', r'country (condition|report)|human rights (report|watch)|amnesty international'),
    ('Court or legal paper', r'\bin the matter of\b|\bi\.?\s?&\s?n\.?\s?dec\b|\bf\.\s?(2d|3d|4th)\b|\bu\.s\.c\.|\bc\.f\.r\.'),
    ('Correspondence', r'\bdear\b|\bsincerely\b|\bregards\b'),
)
# The applicant's own words are known by the name of the file or by a heading. That somebody mentions them makes a letter nobody's declaration.
OWN_WORDS = re.compile(r"\b(?:personal|my(?: own)?|(?:applicant|respondent).s(?: own)?) (?:statement|declaration|affidavit)\b|"
                       r"\b(?:statement|declaration|affidavit) of the (?:applicant|respondent)\b|"
                       r"\b(?:statement|declaration|affidavit) of [^.\n]{3,60}? in support of (?:my|his|her|their)\b", re.I)


def connect():
    ROOT.mkdir(exist_ok=True)
    os.chmod(ROOT, 0o700)
    db = sqlite3.connect(ROOT / 'cases.db')
    db.row_factory = sqlite3.Row
    try: db.execute('pragma secure_delete=on'); db.executescript(SCHEMA)   # deleted words are gone from the file, not only from the lists
    except UnicodeDecodeError: raise sqlite3.DatabaseError('malformed database schema (a name in it is not text)') from None   # damage like any other
    os.chmod(ROOT / 'cases.db', 0o600)
    return db


def norm(text):
    """Normalise for quote matching: Unicode form, quote marks, dashes, whitespace."""
    text = unicodedata.normalize('NFKC', str(text))
    text = text.translate({0x2018: "'", 0x2019: "'", 0x201c: '"', 0x201d: '"', 0x2013: '-', 0x2014: '-',
                           0xa0: ' ', 0xad: None})
    return re.sub(r'\s+', ' ', text).strip()


def log(db, case_id, event, detail=''):
    db.execute('insert into audit(case_id,at,event,detail) values(?,?,?,?)',
               (case_id, time.time(), event, str(detail)[:500]))


def unused(db, table, also=()):
    """The number for a new case or document: behind every one that is in use, or that a paper, a statement or a record still names although its own case or document is gone."""
    names = dict(cases=('documents', 'facts', 'analyses', 'settings', 'audit'), documents=('passages', 'facts'))[table]; column = dict(cases='case_id', documents='doc_id')[table]
    return after([*also, *(r[0] for c, t in (('id', table), *((column, n) for n in names)) for r in db.execute(f'select distinct {c} from {t}'))])


def _called(name): return ' '.join(str(name).split())[:60]


def _gone(name):
    """Under which key the highest number of a deleted case is remembered, as a number of no case. It does not hold the name, only a mark by which the same name is known again."""
    return 'numbers ' + hashlib.sha256(_called(name).casefold().encode()).hexdigest()[:24]


def case_id(db, name, create=True):
    name = _called(name)
    row = db.execute('select id from cases where name=?', (name,)).fetchone()
    if row:
        _put_right(db, row['id'])
        return row['id']
    if not create or not name:
        return None
    # Not the number of a folder that is there already: with a new cases.db it holds the documents of an earlier case.
    cid = unused(db, 'cases', (int(p.name) for p in ROOT.iterdir() if re.fullmatch('[0-9]{1,12}', p.name)))
    db.execute('insert into cases(id,name,created) values(?,?,?)', (cid, name, time.time()))
    log(db, cid, 'case created', name)
    db.execute("insert or replace into settings(case_id,key,value) values(?,'kinds','2')", (cid,))
    db.execute("insert into settings(case_id,key,value) select ?,'numbers',value from settings where case_id=0 and key=?", (cid, _gone(name)))   # there was a case of this name, and its chats still name its papers
    db.commit()
    return cid


def _put_right(db, cid):
    """Before 0.17.0 the kind of a paper was only guessed, and nobody could change it: a paper that named a law was called law, a letter that named
    the applicant's declaration was called that declaration. Such a case gets the present suggestions, once. A paper that cannot be read keeps its kind
    until its place in the store is whole again, and a case whose store takes nothing new still opens."""
    try:
        if db.execute("select 1 from settings where case_id=? and key='kinds'", (cid,)).fetchone():
            return
        damaged, new = False, []
        for d in documents(db, cid):   # read before anything is written: a page that cannot be read spoils what is being written at that time
            try: kind = d['category'] if d['category'] == RETRIEVED else guess_category(d['filename'], '\n'.join(p['text'] for p in passages(db, d['id'])[:60]))
            except sqlite3.Error: damaged = True; continue
            except (TypeError, ValueError): continue   # not a text: only in a changed file
            if kind != d['category']: new.append((kind, d))
        for kind, d in new:
            db.execute('update documents set category=? where id=?', (kind, d['id']))
            log(db, cid, 'category suggested again', f"{d['label']}: {kind}")
        if not damaged: db.execute("insert or replace into settings(case_id,key,value) values(?,'kinds','2')", (cid,))
        db.commit()
    except sqlite3.Error:
        db.rollback()


def guess_category(filename, text):
    """A suggestion from the name and the first page. It is never RETRIEVED."""
    stem, top = re.sub(r'[\s_-]+', ' ', Path(filename).stem), text[:900]
    if OWN_WORDS.search(stem) and not re.search(r'\b(letter|cover|certificate|witness|translator|interpreter)\b', stem, re.I) or any(
            not re.search('[a-z]', re.split(r'[\n.!?:;]', top[:m.start()])[-1]) for m in OWN_WORDS.finditer(top)):
        return 'Applicant declaration'
    probe = (filename + '\n' + text[:4000]).lower()
    for label, pattern in CATEGORY_HINTS:
        if re.search(pattern, probe):
            return label
    return 'Uncategorized'


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        while block := handle.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


def state(doc):
    """'' when the kept original is the file that was imported, else 'missing' or 'changed'."""
    path = Path(str(doc['stored']))
    if not NAMED('case', doc['stored'], doc['case_id']) or path.is_symlink() or not path.is_file():
        return 'missing'
    return '' if path.stat().st_size == doc['bytes'] and sha256_file(path) == doc['sha256'] else 'changed'


def lost(db, cid):
    """{document id: (label, file name, 'missing' or 'changed')} for originals that can no longer back a citation."""
    return {d['id']: (d['label'], d['filename'], s) for d in documents(db, cid) if (s := state(d))}


# ---- macOS itself refuses to read a picture now and then, for seconds or minutes (ocr.py). That says nothing about the page, and it is read when it is tried again.
AGAIN = 'That does not mean that there is no text.'


def refused(pages=None, parts=False):
    """'macOS could not read pages 2, 5 just now', or with `parts` 'macOS could not read parts of …'; without pages it is about a picture. later() finds it again."""
    return 'macOS could not read %s%s just now' % ('parts of ' * parts, 'page%s %s' % ('s' * (len(pages) > 1), ', '.join(map(str, pages))) if pages else 'this picture')


def _pages(said):
    return sorted({n for pages in said for n in (map(int, pages.split(', ')) if pages else [1])})


def later(note):
    """The pages that macOS refused to read, all or in part, from the note caseingest.py wrote; a picture is page 1."""
    return _pages(re.findall(r'macOS could not read (?:parts of )?(?:pages? (\d+(?:, \d+)*)|this picture) just now', note or ''))


def gaps(note):
    """The pages of which parts could not be read, for any reason; a picture is page 1."""
    return _pages(re.findall(r'Parts of (?:pages? (\d+(?:, \d+)*)|this picture) could not be read', note or '') + [str(n) for n in later(note)])


def unseen(note):
    """What of a document was never read at all, in the words of the note caseingest.py wrote, or ''."""
    return '; '.join(re.findall(r'\d+ picture\(s\) were not read|no text could be made out in the picture on pages? \d[\d, -]*|\d+ page\(s\) that are pictures were not read[^;]*|only the first [\d,]+ (?:of \d+ )?(?:pages were indexed|rows were read)', note or ''))


def partly(db, cid):
    """One line for each document of the case with pages that could not be read completely, or were not read, and for each of which no text is there."""
    out, pages = [], lambda g: f"page{'s' * (len(g) > 1)} {', '.join(map(str, g))}"
    for d in documents(db, cid):
        name, wait = f"{d['label']} ({d['filename']}): ", later(d['note'])
        if g := [n for n in gaps(d['note']) if n not in wait]: out.append(name + 'parts of ' + pages(g))
        if not_read := unseen(d['note']): out.append(name + not_read)
        if wait: out.append(name + 'macOS could not read ' + ('it' if d['filename'].lower().endswith(PICTURES) else pages(wait)) + ' when the file was added. Import the same file again to read it')
        elif not db.execute('select 1 from passages where doc_id=?', (d['id'],)).fetchone(): out.append(name + 'no text of it can be searched, so answers cannot draw on it')
    return out


# ---- text read from a picture. One wording for attachments, Knowledge and cases: a lost or wrong character often cannot be noticed (ocr.py)
CAREFUL = 'This text was read from a picture. Single letters or digits can be wrong or missing, even without a warning. Compare important numbers with the original.'
TOLD = ('Single letters or digits in text read from a picture can be wrong or missing, even without a warning. Do not present numbers, names or '
        'dates from it as certain: say that they were read from a picture and should be compared with the original.')
PICTURES = ('.png', '.jpg', '.jpeg', '.webp')


def pictured(note, pages):
    """The pages whose text was read from a picture, from the note caseingest.py wrote. [0]: some, but a note of an older version does not say which."""
    note = note or ''
    if said := re.search(r'text recognition \(OCR\) was used on pages? (\d[\d, -]*)', note):
        return [n for a, b in re.findall(r'(\d+)(?:-(\d+))?', said[1]) for n in range(int(a), int(b or a) + 1)]
    if said := re.search(r'text recognition \(OCR\) was used on (\d+) page\(s\)', note):
        return list(range(1, pages + 1)) if int(said[1]) >= pages else [0]
    return [1] if note.startswith('image; only text recognised') else []


def spans(pages):
    """'page 3', 'pages 1-3, 7' or 'some pages'."""
    runs = []
    for n in sorted(set(pages)):
        if runs and n == runs[-1][1] + 1: runs[-1][1] = n
        else: runs.append([n, n])
    return 'some pages' if 0 in pages else 'page%s %s' % ('s' * (len(set(pages)) > 1), ', '.join('%d-%d' % (a, b) if b > a else str(a) for a, b in runs))


def named(name, pages, label=''):
    """'“scan.pdf”, page 3' or, in a case, 'D1 (scan.pdf), page 3'. A picture has no pages."""
    return ('%s (%s)' % (label, name) if label else '“%s”' % name).replace('*', '') + ('' if name.lower().endswith(PICTURES) else ', ' + spans(pages))


def careful(names, most=5):
    """The note below an answer, or '' when nothing in it was read from a picture."""
    names = list(dict.fromkeys(names))
    return '*%s: %s*' % ('; '.join(names[:most]) + (' and %d more' % (len(names) - most) if len(names) > most else ''), CAREFUL) if names else ''


def marked(row):
    """What the model is told beside one passage (or fact) of a page."""
    pages = pictured(row['note'], row['pages'])
    return 'read from a picture' if row['page'] in pages else 'may have been read from a picture' if 0 in pages else ''


def scans(db, cid, answer=None):
    """The documents of a case read from pictures, for careful(). With `answer`: only the pages it cites, or all of them when it cites none."""
    cited = {}
    for label, page in re.findall(r'\b(D\d+) p\.(\d+)', answer or ''): cited.setdefault(label, set()).add(int(page))
    found = {d['label']: (d['filename'], pages) for d in documents(db, cid) if (pages := pictured(d['note'], d['pages']))}
    if cited: found = {label: (name, use) for label, (name, pages) in found.items() if label in cited and (use := pages if 0 in pages else [n for n in pages if n in cited[label]])}
    return [named(name, pages, label) for label, (name, pages) in found.items()]


def keep(source, stored, digest):
    """Copy an original into the case, read-only, and check the copy."""
    stored.parent.mkdir(parents=True, exist_ok=True)
    if stored.parent.is_symlink() or stored.parent.parent.is_symlink():
        raise IOError('The folder of this case is a link to another place, so nothing was written there')
    if os.path.lexists(stored):
        stored.unlink()   # never through a link
    try:
        shutil.copyfile(source, stored)
        os.chmod(stored, 0o400)
        if sha256_file(stored) != digest:
            raise IOError('Stored copy does not match the original')
    except BaseException:   # half a copy is of no use, and takes the last room on a full disk
        stored.unlink(missing_ok=True)
        raise


def add_document(db, cid, source, filename, pages, note='', category=None):
    """Copy `source` into the case as an immutable original and index its text.

    `pages` is a list of pages, each a list of paragraph strings.
    Returns (document row, True if newly added).
    """
    source = Path(source)
    digest = sha256_file(source)
    existing = db.execute('select * from documents where case_id=? and sha256=?', (cid, digest)).fetchone()
    if existing:
        if state(existing):   # the kept original was lost or altered: this identical file takes its place
            stored = Path(str(existing['stored']))
            if not NAMED('case', existing['stored'], cid) or not re.match(r'D\d+-%s(\.|$)' % digest[:12], stored.name):   # not the name the app gave it: it may be anybody's file, so it gets a new one
                label = existing['label'] if re.fullmatch('D[0-9]{1,9}', str(existing['label'])) else 'D%d' % existing['id']
                stored = ROOT / str(cid) / 'originals' / f'{label}-{digest[:12]}{source.suffix.lower()}'
            keep(source, stored, digest)
            db.execute('update documents set stored=? where id=?', (str(stored), existing['id']))
            log(db, cid, 'original put back', existing['label'])
            db.commit()
        return db.execute('select * from documents where id=?', (existing['id'],)).fetchone(), False
    label = f'D{_highest(db, cid) + 1}'
    stored = ROOT / str(cid) / 'originals' / f'{label}-{digest[:12]}{source.suffix.lower()}'
    keep(source, stored, digest)
    text = '\n'.join(p for page in pages for p in page)
    filename = Path(filename).name[:160]
    doc_id = db.execute(
        'insert into documents(id,case_id,label,filename,sha256,bytes,category,pages,added,stored,note) '
        'values(?,?,?,?,?,?,?,?,?,?,?)',
        (unused(db, 'documents'), cid, label, filename, digest, source.stat().st_size, category or guess_category(filename, text), len(pages),
         time.time(), str(stored), note)).lastrowid
    _index(db, doc_id, pages)
    log(db, cid, 'document added', f'{label} {filename} sha256={digest}')
    db.commit()
    return db.execute('select * from documents where id=?', (doc_id,)).fetchone(), True


def _highest(db, cid):
    """The highest number a paper of this case ever had. A removed one is remembered, so an old reference never leads to another paper."""
    was = db.execute("select value from settings where case_id=? and key='numbers'", (cid,)).fetchone()
    return max([0] + [int(n[1:]) for n in [str(d['label']) for d in documents(db, cid)] + ['D' + str(was and was[0])] if re.fullmatch('D[0-9]{1,5}', n)])


def _paper(db, cid, doc_id):
    doc = db.execute('select * from documents where case_id=? and id=?', (cid, doc_id)).fetchone()
    if not doc: raise ValueError('That document is no longer in this case.')
    return doc


def set_kind(db, cid, doc_id, kind):
    """A person says what a paper is. What the app fetched itself stays what it is, and no other paper becomes that."""
    doc = _paper(db, cid, doc_id)
    if doc['category'] == RETRIEVED or kind not in KINDS: raise ValueError('This document cannot be filed as that.')
    db.execute('update documents set category=? where id=?', (kind, doc_id))
    db.execute("insert or replace into settings(case_id,key,value) values(?,'kinds','2')", (cid,))   # from here on nothing is suggested over it
    log(db, cid, 'category chosen', f"{doc['label']}: {kind}")
    db.commit()


def remove_document(db, cid, doc_id, trash):
    """A paper leaves the case: its text, its statements, and every analysis of the case, for they quote it. The app's own copy of the original
    goes through `trash`; when that refuses, everything stays as it was. Returns the number, which no other paper gets."""
    doc = _paper(db, cid, doc_id); label = str(doc['label'])
    try:
        db.execute("insert or replace into settings(case_id,key,value) values(?,'numbers',?)", (cid, str(_highest(db, cid))))
        db.execute("insert into passage_index(passage_index,rowid,text) select 'delete',id,text from passages where doc_id=?", (doc_id,))
        db.execute('delete from passages where doc_id=?', (doc_id,))
        db.execute('delete from facts where doc_id=?', (doc_id,))
        db.execute('delete from analyses where case_id=?', (cid,))
        db.execute('delete from documents where id=?', (doc_id,))
        db.execute("update audit set detail=? where case_id=? and substr(detail,1,?)=?", (label, cid, len(label) + 1, label + ' '))   # the log named the file
        db.execute("insert into passage_index(passage_index) values('optimize')")
        log(db, cid, 'document removed', label)
        copy = Path(str(doc['stored']))
        if NAMED('case', doc['stored'], cid) and copy.is_file() and not copy.is_symlink():
            os.chmod(copy, 0o600)
            trash(copy)
        db.commit()
    except BaseException:
        db.rollback()
        raise
    try: db.execute('vacuum')   # older versions left words in the unused parts of the file
    except sqlite3.Error: pass
    return label


def held(db, name):
    """What a case of this name holds already: dict(name, docs, added), or None when there is no such case or it is empty. Nothing is made."""
    row = db.execute('select c.name,count(d.id) docs,min(d.added) added from cases c join documents d on d.case_id=c.id where c.name=? collate nocase group by c.id order by c.name=? desc', (_called(name),) * 2).fetchone()
    return dict(name=row['name'], docs=row['docs'], added=row['added']) if row else None


def delete_case(db, name, trash):
    """A whole case leaves this Mac: its papers, their text, its statements, analyses, settings and log. The folder with the app's copies of the originals goes
    through `trash`; when that refuses, everything stays as it was. Its chats stay, so the highest number of its papers is remembered (`_gone`): in a new case of
    this name no other paper gets one of the old numbers."""
    row = db.execute('select id from cases where name=?', (_called(name),)).fetchone()
    if not row: raise ValueError('This case is no longer there.')
    cid = row['id']; mine = '(select id from documents where case_id=?)'
    try:
        if most := _highest(db, cid): db.execute('insert or replace into settings(case_id,key,value) values(0,?,?)', (_gone(name), str(max(most, *(int(r[0]) for r in db.execute('select value from settings where case_id=0 and key=?', (_gone(name),)) if str(r[0]).isdecimal()), 0))))
        db.execute(f"insert into passage_index(passage_index,rowid,text) select 'delete',id,text from passages where doc_id in {mine}", (cid,))
        db.execute(f'delete from passages where doc_id in {mine}', (cid,))
        for table in ('facts', 'analyses', 'settings', 'audit', 'documents'): db.execute(f'delete from {table} where case_id=?', (cid,))
        db.execute('delete from cases where id=?', (cid,))
        db.execute("insert into passage_index(passage_index) values('optimize')")
        folder = ROOT / str(cid)
        if folder.is_dir() and not folder.is_symlink() and not ROOT.is_symlink(): trash(folder)
        db.commit()
    except BaseException:
        db.rollback()
        raise
    try: db.execute('vacuum')
    except sqlite3.Error: pass


def read_again(db, doc, pages, note):
    """Put a new reading in the place of one that macOS had refused, unless the new one lacks a page that is there now. Returns whether it did."""
    if not set(later(note)) < set(later(doc['note'])) or len(pages) != doc['pages']:
        return False
    text = '\n'.join(p for page in pages for p in page)
    empty = not db.execute('select 1 from passages where doc_id=?', (doc['id'],)).fetchone()
    for row in passages(db, doc['id']):   # an index beside its table has to be told what it forgets
        db.execute("insert into passage_index(passage_index,rowid,text) values('delete',?,?)", (row['id'], row['text']))
    db.execute('delete from facts where doc_id=?', (doc['id'],))   # they are found anew: facts_version says so
    db.execute('delete from passages where doc_id=?', (doc['id'],))
    _index(db, doc['id'], pages)
    db.execute("update documents set note=?, facts_version='', category=? where id=?",
               (note, guess_category(doc['filename'], text) if empty else doc['category'], doc['id']))
    log(db, doc['case_id'], 'document read again', f"{doc['label']} {doc['filename']}")
    db.commit()
    return True


def _index(db, doc_id, pages):
    for page_number, page in enumerate(pages, 1):
        for para_number, para in enumerate(page, 1):
            pid = db.execute('insert into passages(doc_id,page,para,text) values(?,?,?,?)',
                             (doc_id, page_number, para_number, para)).lastrowid
            db.execute('insert into passage_index(rowid,text) values(?,?)', (pid, para))


def documents(db, cid):
    return db.execute('select * from documents where case_id=? order by id', (cid,)).fetchall()


def passages(db, doc_id):
    return db.execute('select * from passages where doc_id=? order by page,para', (doc_id,)).fetchall()


def ref(row):
    """Human-readable pointer such as 'D2 p.3 ¶4'."""
    return f"{row['label']} p.{row['page']} ¶{row['para']}"


_POINTER = re.compile(r'\bD\d{1,6}\b(?: p\.\d+)?(?: ¶\d+)?')


STOP = set('the and for that with this from have has had was were are not but you your his her their they them '
           'what when where which who whom how why did does about into than then there here been being would '
           'could should'.split())


CJK = r'[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+'
INDIC = r'[\u0900-\u0dff]'   # Hindi, Nepali, Bengali, Tamil and their neighbours: a vowel sign belongs to its word, and many words have two letters


def _words(query):
    """The words of a question as the index holds them, without the ones that say little."""
    query = re.sub(CJK, ' ', query.lower())
    whole = ''.join(c if c.isalnum() or c == '_' or unicodedata.category(c) in ('Mn', 'Mc') else ' ' for c in query).split()
    found = [w for w in whole if re.search(INDIC, w) and len(w) > 1] + [w for w in re.findall(r'\w{3,}', query) if not re.search(INDIC, w)]
    return [w for w in dict.fromkeys(found) if w not in STOP][:24]


_FOUND = ('select p.id,p.page,p.para,p.text,d.label,d.filename,d.category,d.note,d.pages from passage_index '
          'join passages p on p.id=passage_index.rowid join documents d on d.id=p.doc_id ')


def search(db, cid, query, limit=12):
    """Search over a case's passages, best matches first: by words, and for Chinese and Japanese, which the word index
    takes a whole run of for one word, by each two signs that stand together."""
    words = _words(query)
    hits = []
    if words:
        match = ' OR '.join('"' + w.replace('"', '') + '"' for w in words)
        hits = db.execute(_FOUND + 'where passage_index match ? and d.case_id=? order by bm25(passage_index) limit ?', (match, cid, limit)).fetchall()
    pairs = list(dict.fromkeys(run[k:k + 2] for run in re.findall(CJK, unicodedata.normalize('NFKC', query)) for k in range(len(run) - 1)))[:40]
    if not pairs:
        return hits
    has = {}
    for row in db.execute('select p.id,p.text from passages p join documents d on d.id=p.doc_id where d.case_id=?', (cid,)):
        text = unicodedata.normalize('NFKC', row['text'])
        if found := [w for w in pairs if w in text]:
            has[row['id']] = found
    often = {w: sum(w in found for found in has.values()) for w in pairs}   # two signs that stand everywhere say little
    best = sorted(has, key=lambda i: (-sum(1 / often[w] for w in has[i]), i))[:limit]
    rows = [db.execute(_FOUND + 'where p.id=?', (i,)).fetchone() for i in best]
    return [*rows, *(h for h in hits if h['id'] not in best)][:limit]


def facts(db, cid):
    return db.execute(
        'select f.*,d.label,d.filename,d.category,d.note,d.pages,p.page,p.para,p.text as passage from facts f '
        'join documents d on d.id=f.doc_id join passages p on p.id=f.passage_id '
        'where f.case_id=? order by d.id,p.page,p.para,f.id', (cid,)).fetchall()


def indexed(doc):
    """How far the statements of a document were looked for: (the passage where it goes on, or None at the end; the passages for which the model gave no usable list; that model),
    or None when it has not begun. facts_version holds it, so a stopped run goes on where it was."""
    m = re.fullmatch(re.escape(EXTRACTOR) + r'(?: next (\d{1,18}))?(?: lacks((?: \d{1,18})+) with (.*))?', str(doc['facts_version'] or ''))
    return m and (int(m[1]) if m[1] else None, [int(n) for n in (m[2] or '').split()], m[3] or '')


def set_indexed(db, doc_id, at=None, lacks=(), model=''):
    db.execute('update documents set facts_version=? where id=?', (EXTRACTOR + (f' next {at}' if at else '') + (' lacks ' + ' '.join(map(str, lacks)) + ' with ' + model if lacks else ''), doc_id))


def unread(db, cid):
    """What no analysis of this case could take into account: ([documents without an indexed statement], [passages the model could not index], [documents that are not finished])."""
    silent, lost, open_ = [], [], []
    for d in documents(db, cid):
        if d['category'] == RETRIEVED: continue
        name, state_ = f"{d['label']} ({d['filename']})", indexed(d)
        if not state_ or state_[0]: open_.append(name)
        elif not db.execute('select 1 from facts where doc_id=?', (d['id'],)).fetchone(): silent.append(name)
        lost += [ref(dict(p, label=d['label'])) for p in passages(db, d['id']) if state_ and p['id'] in state_[1]]
    return silent, lost, open_


def whole(text, quote, most=600):
    """The complete sentences of `text` that `quote` was taken from: a quotation neither begins behind a "not" nor leaves out the date before it."""
    spans, at = [], 0
    for s in sentences(text): a = text.index(s, at); at = a + len(s); spans.append((a, at))
    i = text.index(quote); j = i + len(quote)
    a, b = max((s for s, _ in spans if s <= i), default=0), min((e for _, e in spans if e >= j), default=len(text))
    if b - a > most:   # a sentence without an end, as in a table: only complete words, from a denial right before them on
        if m := list(_NO.finditer(text[max(a, i - 60):i])): i = max(a, i - 60) + m[-1].start()
        while i > a and not text[i - 1].isspace(): i -= 1
        while j < b and not text[j].isspace(): j += 1
        a, b = i, j
    return re.sub(r'^\(?\d{1,3}[.)]\s+(?=\D{12})', '', text[a:b])


def add_fact(db, cid, doc_id, passage, item):
    """Store one extracted fact if its quote really occurs in the passage. Returns True if stored (or already there)."""
    quote, text = norm(item.get('quote', '')), norm(passage['text'])
    if len(quote) < 12 or quote not in text:
        return False
    quote = whole(text, quote)
    kind = item.get('type') if item.get('type') in FACT_TYPES else 'other'
    def field(key):   # as the document writes it, or nothing
        said = norm(item.get(key) or '')
        found = said and re.search(r'(?<!\w)' + re.escape(said) + r'(?!\w)', quote, re.I)
        return found[0] if found else ''
    there = [d for d in dates(quote) if d[1] is not None]; date = field('date')
    if not date:   # another spelling of a date that stands there, or the only date in these words; never one that was worked out
        date = next((d[3] for d in there if any(dated(g, [d]) for g in dates(item.get('date') or ''))), there[0][3] if len(there) == 1 else '')
    if not db.execute('select 1 from facts where passage_id=? and quote=? and type=?', (passage['id'], quote, kind)).fetchone():
        db.execute('insert into facts(case_id,doc_id,passage_id,quote,type,date,place,actor,summary,extractor) values(?,?,?,?,?,?,?,?,?,?)',
                   (cid, doc_id, passage['id'], quote, kind, date[:60], field('place')[:120], field('actor')[:160], quote, EXTRACTOR))
    return True


def facts_hash(db, cid, extra=''):
    """Fingerprint of the current evidence, used to reuse an analysis until evidence changes: the statements themselves and what kind of paper they come from.
    Their numbers alone are not enough, SQLite gives those of deleted rows again."""
    rows = db.execute('select f.id,d.label,d.category,f.quote,f.type,f.date,f.place,f.actor from facts f join documents d on d.id=f.doc_id where f.case_id=? order by f.id', (cid,))
    return hashlib.sha256((EXTRACTOR + '|' + json.dumps([tuple(r) for r in rows]) + '|' + extra).encode()).hexdigest()


def cached(db, cid, kind, input_hash):
    row = db.execute('select result from analyses where case_id=? and kind=? and input_hash=? order by id desc limit 1',
                     (cid, kind, input_hash)).fetchone()
    return json.loads(row['result']) if row else None


VERSIONS = dict(contradictions='contradictions-v2', nexus='nexus-v2', adversarial='adversarial-v2')   # raised when an analysis is made in another way


def current(db, cid, kind):
    """The analysis of this kind that belongs to the statements as they are now, whole or in part (see incomplete), or None. An older one is not shown as a new one."""
    key = facts_hash(db, cid, VERSIONS[kind])
    row = db.execute('select result from analyses where case_id=? and kind=? and input_hash in (?,?) order by id desc limit 1', (cid, kind, key, key + '|part')).fetchone()
    return json.loads(row['result']) if row else None


def save_analysis(db, cid, kind, input_hash, result):
    db.execute('insert into analyses(case_id,kind,created,input_hash,result) values(?,?,?,?,?)',
               (cid, kind, time.time(), input_hash, json.dumps(result)))
    if not kind.endswith('-part'): log(db, cid, 'analysis saved', kind)
    db.commit()


# ---- What a written sentence says is compared with the words of its source, letter by letter: dates, times, numbers, sides of the body, names, quotations,
# laws. This compares details. Whether a sentence means what its source means is for people to judge, and every text that uses this says so.
MONTHS = {m: i for i, m in enumerate('january february march april may june july august september october november december'.split(), 1)}
MONTHS.update({m[:3]: i for m, i in list(MONTHS.items())}, sept=9)
for months in ('januar februar märz april mai juni juli august september oktober november dezember', 'enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre',
               'janvier février mars avril mai juin juillet août septembre octobre novembre décembre', 'janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro',
               'gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre'):   # papers in other languages
    MONTHS.update((m, i) for i, m in enumerate(months.split(), 1))
_MONTH = r'\b(' + '|'.join(sorted(MONTHS, key=len, reverse=True)) + r')\b\.?'
_YEAR, _TH, _OF = r'(\d{4})(?!\d)', r'(?!\d)(?:\s?(?:st|nd|rd|th|er|º)\b)?', r'(?:(?:of|del?|di)\s+)?'
_DATES = [(order, re.compile(pattern, re.I)) for order, pattern in (
    ('ymd', r'(?<![\d.,/-])(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)'),
    ('dmy', r'(?<![\d.,:/-])(\d{1,2})' + _TH + r'\.?[\s-]*(?:day\s+)?' + _OF + _MONTH + r'(?:,?[\s-]*' + _OF + _YEAR + ')?'),
    ('mdy', _MONTH + r'\s*(\d{1,2})' + _TH + r'(?:,?\s*' + _YEAR + ')?'),
    ('my', _MONTH + r',?\s*' + _OF + _YEAR),
    ('?', r'(?<![\d.,/-])(\d{1,2})([./-])(\d{1,2})\2(\d{4}|\d{2})(?!\d)'),
    ('d', r'\bthe\s+(\d{1,2})\s?(?:st|nd|rd|th)\b'))]
_TIME = re.compile(r'(?<![\d:.,])(\d{1,2})(?:[:.](\d{2}))?\s?([ap])\.?\s?m\b\.?|(?<![\d:.,])(\d{1,2}):(\d{2})(?![\d:])', re.I)


def _taken(text):
    """(the dates of a text as dates() gives them, its times, the text without both)."""
    out, times, text = [], {}, norm(text)
    for order, pattern in _DATES:
        def found(m):
            g = m.groups()
            if order == '?':   # 14/03/2023 can only be a day of March; 03/04/2023 can be read in two ways and equals nothing but itself
                a, b, y = int(g[0]), int(g[2]), int(g[3])
                d, mon = (a, b) if b <= 12 and (g[1] == '.' or a > 12 or a == b) else (b, a) if a <= 12 < b else (0, 0)
                if len(g[3]) == 2 or not 1 <= d <= 31: d = mon = y = 0
            else:
                part = dict(zip(order, g)); mon = part.get('m')
                d, mon, y = (int(v) if v else None for v in (part.get('d'), mon if mon is None or mon.isdigit() else MONTHS[mon.lower()], part.get('y')))
                if mon is not None and not 1 <= mon <= 12 or d is not None and not 1 <= d <= 31: return m[0]
            out.append((d, mon, y, m[0].strip(' ,'))); return ' ; '
        text = pattern.sub(found, text)
    def clock(m): times[int(m[1] or m[4]), int(m[2] or m[5] or 0), (m[3] or '').lower()] = m[0]; return ' ; '
    return out, times, _TIME.sub(clock, text)


def dates(text):
    """[(day, month, year, as written)] of the dates in a text, None for a part that is not written and 0 for one that cannot be told."""
    return _taken(text)[0]


def dated(date, others):
    """Whether one of these dates says the same, day, month and year together. What is not written there was not said."""
    return any(date[3].lower() == o[3].lower() or date[1] != 0 != o[1] and all(a is None or a == b for a, b in zip(date[:3], o[:3])) for o in others)


_QUOTED = re.compile(r'“([^“”\n]{1,900})”|„([^“”„\n]{1,900})[“”]|«([^«»\n]{1,900})»|»([^«»\n]{1,900})«|‘((?:[^‘’\n]|(?<=\w)’(?=\w)){1,900})’(?!\w)|"([^"\n]{1,900})"|'
                     r"(?<![\w'])'((?:[^'\n]|(?<=\w)'(?=\w)){1,900})'(?![\w'])")


def quotations(text):
    """[(start, end, words)] of what stands in quotation marks of any kind, paired in the order in which they stand."""
    return [(m.start(), m.end(), w) for m in _QUOTED.finditer(text) if (w := next(g for g in m.groups() if g is not None).strip())]


_NAME = r'(?-i:[A-Z])[\w.&’\'-]*'
_LAW = re.compile(r'\bmatter\s+of\s+' + _NAME + r'(?:[ -](?-i:[A-Z&])[\w.&’\'-]*)*'
                  r'|\b' + _NAME + r'(?:\s+(?:' + _NAME + r'|of|the|and|&)){0,12}\s+vs?\.?\s+' + _NAME + r'(?:\s+' + _NAME + r'){0,12}'
                  r"|\b\d{1,3}\s+(?:U\.?\s?S\.?|S\.?\s?Ct\.?|L\.?\s?Ed\.?(?:\s?2d)?|F\.?\s?(?:2d|3d|4th|Supp\.?(?:\s?[23]d)?|App['’]?x\.?)|F(?:ed)?\.?\s?R(?:eg)?\.?|I\.?\s?&\s?N\.?(?:\s?Dec\.?)?)\s+(?:at\s+)?\d{1,6}\b"
                  r'|\(\s*(?:\d{1,2}(?:st|nd|rd|th|d)\s+Cir\.?|BIA|A\.?\s?G\.?|U\.\s?S\.|S\.\s?Ct\.)\s*,?\s*(?:19|20)\d\d\s*\)'
                  r'|\b(?:\d{1,2}\s+)?(?:U\.?\s?S\.?\s?C\.?|C\.?\s?F\.?\s?R\.?|(?-i:INA))(?!\w)(?:\s*(?:§+|sections?|sec\.|part)?\s*\d[\w.]*(?:\(\w+\))*)?'
                  r'|§+\s*\d[\w.]*(?:\(\w+\))*'
                  r'|\b(?!(?:an?|any|each|every|no|one|the|this|that|my|his|her|our|their)\s)' + _NAME + r'(?:\s+(?:' + _NAME + r'|and|of|the|on|for|against)){0,12}\s+(?-i:Act|Convention|Protocol|Statute)\b(?:\s+of\s+(?:19|20)\d\d)?'
                  r'|(?-i:\bConvention\s+[Aa]gainst\s+Torture|\bIIRIRA\b)', re.I)


def laws(text):
    """[(start, end, words)] of the laws, regulations and decisions that a text names."""
    return [(m.start(), m.start() + len(w), w) for m in _LAW.finditer(text) if (w := m[0].rstrip('.,'))]


def named_as(law):
    """The forms in which a law or decision counts as the same: without spaces and dots, and with or without the paragraph in brackets and the word before the names of a case."""
    law = re.sub(r'^.*?(?=\S+\s+vs?\.?\s)', '', law); return {re.sub(r'\W+', '', v.lower()) for v in (law, re.sub(r'(?:\(\w+\))+$', '', law))}


_SHORT = re.compile(r'\b(?:Mr|Mrs|Ms|Dr|Prof|St|Nos?|vs?|Jr|Sr|Inc|Ltd|Co|Sec|Art|Gen|Col|Sgt|Lt|Capt|approx|ca|cf|etc|pp?|para|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec|Cir|Supp|[ap]\.\s?m|[a-z]\.[a-z]|(?-i:[A-Z]))\.$', re.I)


def sentences(text):
    """The sentences of a text. None ends inside a quotation or the name of a law, or behind an abbreviation; the number of a paragraph stands alone."""
    text = norm(text); whole = [(a, b) for a, b, _ in quotations(text) + laws(text)]
    out, start = [], 0
    for m in re.finditer(r'[.!?…]["\')\]]*\s+(?=["\'(\[]*[^\Wa-z_])', text):
        before = text[max(start, m.start() - 40):m.start() + 1]
        if any(a <= m.start() and m.end() <= b for a, b in whole) or _SHORT.search(before) or re.search(r'\d\.$', before) and re.match(_MONTH, text[m.end():], re.I): continue
        out.append(text[start:m.end()].strip()); start = m.end()
    return [s for s in out + [text[start:].strip()] if s]


COUNTS = set('one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety '
             'hundred thousand million billion dozen half double triple once twice thrice first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth'.split())
SIDES = {'left', 'right', 'upper', 'lower'}
_WORD = re.compile(r'\d+(?:[.,]\d+)*|[^\W\d_]+')
_NO = re.compile(r"\b(?:not|no|never|none|nobody|nothing|nowhere|neither|nor|without|cannot)\b|n't\b", re.I)


def _stem(word):
    if word[0].isdigit(): return re.sub(r',(?=\d{3}(?!\d))', '', word)
    if word.endswith(('man', 'men')): return word[:-2] + 'en'
    stem = re.sub(r'(?:ing|ied|ies|ed|es|en|s|e|y)$', '', word)
    return re.sub(r'([^aeiou])\1$', r'\1', stem) if len(stem) > 2 else word


_UNIT = re.compile(r'(?:second|minute|hour|day|night|week|month|year|decade|mile|kilomet(?:er|re)|met(?:er|re)|dollar|euro|pound|child|boy|girl)s?|km|percent|children|(?:wo)?m[ae]n', re.I)
_PART = re.compile(r'(?:arm|forearm|hand|wrist|elbow|shoulder|leg|knee|foot|ankle|eye|ear|cheek|hip|finger|thumb|toe|rib|lung|kidney|temple|jaw|breast|thigh|calf|shin|heel|side)s?|feet|calves', re.I)
_TOLD = re.compile(r'(?:incident|document|statement|declaration|record|passage|source|account|version|reason|point|question|concern|difference|perspective|interpretation)s', re.I)   # what an analysis counts itself
LOOSE = {'one', 'once', 'second', 'first', 'third', 'half', 'left', 'right', 'upper', 'lower', 'double'}   # alone, these mostly count and place nothing
# Words that begin a sentence with a capital and are no names. For all others the word list of macOS is asked.
STARTS = set('the a an and or but i me my we us our you your he him his she her it its they them their this that these those there here who whom whose which what when where why how is are was were be do does '
             'did has have had can could may might must shall should will would of in on at to for from with by near under over before after during until since while because although though however as also '
             'whether according despite against between among through within upon then thus therefore if so not no nor neither nothing nobody some several all any both each every another other only even still yet moreover furthermore additionally yes such mr mrs ms dr'.split())
_DIGITS = dict(zip('one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty'.split(), map(str, range(1, 21))))
_everyday = []


def _ordinary(word):
    if not _everyday:
        try: _everyday.append({w for line in open('/usr/share/dict/words', encoding='utf-8') if (w := line.strip()) and w[0].islower()})
        except (OSError, UnicodeDecodeError): _everyday.append(set())   # then such a word counts as a name
    low = word.lower()
    return any(w in _everyday[0] for w in (low, low.removesuffix('s'), low.removesuffix('es'), low.removesuffix('d'), low.removesuffix('ed'), low.removesuffix('ing'), low.removesuffix('ies') + 'y'))


_GERMAN = set('der die das und ist nicht ein eine einen einem den dem des von zu mit sie er es auf im am vom zum zur wurde wurden hat haben sich als bei nach aus dass'.split())
_ROMANCE = set('el la los las un una unos y que por para con su sus fue del al le les des du et est dans une il elle pas qui o os um uma e foi da do na no não di che per'.split())


def language(sentence):
    """'de', 'other' or 'en', roughly: other languages have other rules for a capital."""
    words = re.findall(r'[^\W\d_]+', sentence.lower()); own = sum(w in STARTS for w in words); de, ro = (sum(w in s for w in words) for s in (_GERMAN, _ROMANCE))
    return 'de' if de > 1 and de > own else 'other' if ro > 1 and ro > own else 'en'


def _names(sentence, allowed):
    """The names in a sentence, words with capitals beside each other taken together: [['Mira', 'Kestrel'], ['Harrow']]. In German every noun has a capital, so none is told apart."""
    runs, run, end, speech = [], [], None, language(sentence)
    if speech == 'de': return []
    for m in re.finditer(r'[^\W\d_]+', sentence):
        w, first = m[0], not re.search(r'\w', sentence[:m.start()])
        name = len(w) > 1 and w[0].isupper() and w.lower() not in STARTS | COUNTS | allowed
        if name and first and not re.match(r'[ -][^\Wa-z_]', sentence[m.end():]) and (speech == 'other' or _ordinary(w)): name = False
        if name and run and sentence[end:m.start()] in (' ', '-'): run.append(w)
        elif name: run = [w]; runs.append(run)
        else: run = []
        end = m.end()
    return runs


def unsupported(text, sources, allowed=()):
    """The dates, times, numbers, sides of the body, names, quotations and laws of a text that none of its cited `sources` contains, as they are written. An empty list
    means that the text adds no such detail. This compares details, not meaning. `allowed`: names that may stand there."""
    text, source = _POINTER.sub(' ; ', text), ' ; '.join(sources); whole_source, bad = norm(source).lower(), []; tight = re.sub(r'\W+', '', whole_source)
    for take, stands in ((quotations, lambda w: said_in(w, whole_source)), (laws, lambda w: any(v in tight for v in named_as(w)))):
        for a, b, words in reversed(take(text)):
            if not stands(words): bad.insert(0, ('“%s”' if take is quotations else '%s') % norm(words)[:80])
            text = text[:a] + ' ; ' + text[b:]
    (days, times, text), (others, clock, rest) = _taken(text), _taken(source)
    bad += [d[3] for d in days if not dated(d, others)] + [said for at, said in times.items() if at not in clock]
    for m in re.findall(r'\b(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)-\w+', text, flags=re.I):   # twenty-five is one number
        if m.lower() not in rest.lower(): bad.append(m)
        text = text.replace(m, ' ; ', 1)
    key = lambda w: _DIGITS.get(w) or _stem(w)   # "3 men" and "three men" are the same number
    words, there = _WORD.findall(text), [key(w) for w in _WORD.findall(rest.lower())]
    for n, w in enumerate(words):
        low = w.lower(); count = w[0].isdigit() or low in COUNTS
        if not count and low not in SIDES or low in allowed: continue
        beside = next((v for v in words[n + 1:n + 3] if (_UNIT if count else _PART).fullmatch(v)), '')
        if count and not beside and n + 1 < len(words) and _TOLD.fullmatch(words[n + 1]): continue
        if key(low) not in there: bad += [(w + ' ' + beside).strip()] if beside or low not in LOOSE else []
        elif beside and not (count and low in LOOSE) and not any(t == key(low) and key(beside.lower()) in there[i + 1:i + 4] for i, t in enumerate(there)): bad.append(w + ' ' + beside)
    known = ' '.join(re.findall(r'[^\W_]+', whole_source)); stands = lambda *names: re.search(r'\b%s\b' % re.escape(' '.join(names).lower()), known)
    for run in [r for s in sentences(text) for r in _names(s, {w.lower() for w in allowed})]:
        title = len(run) > 1 and (_ordinary(run[0]) or re.search(r'\b%s\b' % re.escape(run[0].lower()), rest))   # "Neighbour Reller"
        if not stands(*run) and not (title and stands(*run[1:])): bad.append(' '.join(run))
    return list(dict.fromkeys(bad))


def said_in(words, text):
    """Whether quoted words stand in `text` (normalised, small letters), letter by letter; three dots or a [bracket] in the quotation stand for something left out."""
    at = 0
    for part in re.split(r'\.{3,}|\[[^\]]*\]', norm(words).lower()):
        if part := part.strip(' .,;:!?'):
            at = text.find(part, at)
            if at < 0: return False
            at += len(part)
    return True


def standing(db, cid):
    """A function: do these quoted words, or with law=True this law or decision, stand anywhere in the documents of the case or in a text that was fetched for it?"""
    docs = documents(db, cid); texts = [norm(' '.join(p['text'] for p in passages(db, d['id']))).lower() for d in docs]
    tight = [re.sub(r'\W+', '', t) for t in texts + [norm(d['filename']).lower() for d in docs if d['category'] == RETRIEVED]]
    return lambda words, law=False: any(v in t for v in named_as(words) for t in tight) if law else any(said_in(words, t) for t in texts)


# Names that an analysis may use although a passage does not have them
ROLES = set('applicant respondent declarant witness witnesses harbor denbox ai asylum immigration officer officers judge judges court courts board appeals department homeland security uscis dhs '
            'eoir bia government state federal attorney counsel united states america american english incident declaration statement medical police record report'.split())
NO_LAW = '[A sentence was taken out here: it named a law or a decision that stands neither in the documents of this case nor in a text that was fetched.]'
NO_WORDS = '[A sentence was taken out here: it quoted words that stand in no document of this case.]'


def backed(text, sources, stands, allowed=(), place='the cited passage'):
    """(text, marked, taken out) for sentences that a model wrote. Details that the cited `sources` do not have are named right behind their sentence. A sentence that names a law or a
    decision, or quotes three words or more, that stand nowhere in the case is taken out, and a line says so. Nothing here makes sure that a sentence means what its source means."""
    out, marked, gone = [], 0, 0
    for s in sentences(text):
        line = NO_LAW if any(not stands(w, True) for *_, w in laws(s)) else NO_WORDS if any(not stands(w) for *_, w in quotations(s) if len(w.split()) > 2) else ''
        if line:
            gone += 1
            if out[-1:] != [line]: out.append(line)
            continue
        bad = unsupported(s, sources, ROLES | set(allowed)); marked += bool(bad)
        out.append(s + ' [NOT FOUND in %s: %s]' % (place, ', '.join(bad)) if bad else s)
    return ' '.join(out), marked, gone


# References as a model writes them: [D1 p.1 ¶5], [D1 p.1 ¶5; D3 p.2 ¶1-3], (D1, page 1, para. 5), or D1 p.1 ¶5 without brackets
_PAGE, _PARA, _NUM = r'\bp(?:p|g|ages?)?\.?(?=\s*\d)', r'(?:¶+|§+|\bpar(?:a(?:graph)?s?)?\.?(?=\s*\d))', r'\d{1,6}(?:\s*[-–]\s*\d{1,6})?'
_FULL = r'\bD\s?\d{1,6}\b[\s,:]*' + _PAGE + r'\s*' + _NUM + r'(?:[\s,:]*' + _PARA + r'\s*' + _NUM + r'(?:\s*(?:,|&|and)\s*(?:¶\s*)?\d{1,6}(?![\w.]))*)?'
_REFS = re.compile(r'\[[^\[\]\n]*?\bD\s?\d{1,6}\b[^\[\]\n]*\]|\((?:see\s+)?' + _FULL + r'(?:[\s,;&]+(?:and\s+)?' + _FULL + r')*\)|' + _FULL, re.I)
_ENDS = re.compile(r'\s*\[(?:D\d|reference removed)[^\]]*\]')
_BULLET = re.compile(r'\s*(?:(?:[#>*+•|-]+|\**\d{1,3}[.)]\**)\s+)*')


def _pointers(group):
    """[(label, page, paragraph)] of the references in such a group; None stands for a page or paragraph that is not named."""
    out, label, page, kind, whole_page = [], None, None, '', False
    for m in re.finditer(r'\bD\s?(?P<doc>\d{1,6})\b|(?P<page>%s)|(?P<para>%s)|(?P<n>\d{1,6})(?:\s*[-–]\s*(?P<to>\d{1,6}))?' % (_PAGE, _PARA), group, re.I):
        if m['doc'] or m['page'] and page is not None:
            if whole_page: out.append((label, page, None))
        if m['doc']: label, page, kind, whole_page = 'D' + m['doc'], None, '', True
        elif m['page']: kind = 'page'
        elif m['para']: kind = 'para'
        elif label and kind:
            some = range(int(m['n']), min(int(m['to'] or m['n']), int(m['n']) + 40) + 1)
            if kind == 'page': out += [(label, n, None) for n in some[:-1]]; page, whole_page = some[-1] if some else int(m['n']), True
            else: out += [(label, page, n) for n in some]; whole_page = False
    return out + [(label, page, None)] * whole_page


def answered(text, hits, stands, question=''):
    """An answer about a case, after it was compared with the passages it was given (hits). References get one form, and those to other passages are taken out. The sentences
    of a line are compared with the passages they cite, else with those of their line, else with all that were searched (backed()). The note below it says what was done."""
    known, n = {}, dict(good=0, bad=0, marked=0, gone=0, loose=0, other=0)
    for h in hits: known.setdefault(h['label'], []).append(h)
    fits = lambda p: [h for h in known.get(p[0], ()) if p[1] in (None, h['page']) and p[2] in (None, h['para'])]
    def tidy(m):
        there = list(dict.fromkeys(_pointers(m[0]))); right = [p for p in there if fits(p)]; n['good'] += len(right); n['bad'] += len(there) - len(right)
        named = dict.fromkeys(ref(fits(p)[0]) if p[2] else p[0] + (' p.%d' % p[1] if p[1] else '') for p in right)
        return ' '.join(['[' + '; '.join(named) + ']'] * bool(named) + ['[reference removed: not among the retrieved passages]'] * (len(right) < len(there)))
    out, lines = [], _REFS.sub(tidy, text).split('\n')
    for i, line in enumerate(lines):
        row = line.lstrip().startswith('|'); start = '' if row else _BULLET.match(line)[0]; parts, new, changed = [], [], False
        if row and re.fullmatch(r'\s*\|?[\s:|-]*---[\s:|-]*', ''.join(lines[i + 1:i + 2])): out.append(line); continue   # the names of the columns
        for s in [line] if row else sentences(line[len(start):]):   # a reference behind the full stop belongs to the sentence before it
            while parts and (m := re.match(_ENDS.pattern + r'[\s.;,]*', s)): parts[-1] += ' ' + m[0].strip(); s = s[m.end():]
            if s: parts.append(s)
        cited = [[h for r in _ENDS.findall(s) for p in _pointers(r) for h in fits(p)] for s in parts]; line_cites = [h for c in cited for h in c]
        for s, own in zip(parts, cited):
            use, bare = own or line_cites, _ENDS.sub('', s)
            said, marked, gone = backed(bare, [h['text'] for h in use or hits] + [question] * (not use), stands if use else lambda w, law=False: stands(w, law) or not law and said_in(w, norm(question).lower()),
                                        place='the cited passage' if use else 'the passages that were searched')
            n['marked'] += marked; n['gone'] += gone; n['loose'] += not use and bool(unsupported(bare, [], ROLES)); n['other'] += language(bare) == 'de'
            changed |= bool(marked or gone)
            if row and gone: said = '| ' + (NO_LAW if NO_LAW in said else NO_WORDS).replace('A sentence', 'A row') + ' |'
            elif row and marked: said = re.sub(r'\s*\|?\s*$', lambda m: ' ' + ' '.join(re.findall(r'\[NOT FOUND[^\]]*\]', said)) + ' |', s, count=1)
            else: said += ''.join(_ENDS.findall(s)) * (not gone)
            new.append(said)
        out.append(start + ' '.join(new) if changed else line)
    some = lambda count, what: '%d %s%s' % (count, what, 's' * (count != 1))
    note = 'Source check: %s to passages that were searched' % some(n['good'], 'reference') + (', %d removed because they led to no such passage' % n['bad'] if n['bad'] else '')
    note += '. Dates, numbers, names, quotations and laws were compared with these passages: ' + (
        '%s marked, %d taken out' % (some(n['marked'], 'sentence'), n['gone']) if n['marked'] or n['gone'] else 'nothing was missing there')
    note += ('. For %s no passage is cited' % some(n['loose'], 'sentence') if n['loose'] else '') + ('. Names in %s were not compared, because of the language' % some(n['other'], 'sentence') if n['other'] else '') + '. Whether a sentence means the same as its passage was not checked: read the passage'
    return '\n'.join(out) + '\n\n*%s. Searched %s by keyword; relevant text using different wording may have been missed.*' % (note, some(len(hits), 'passage'))


def find_quote(db, cid, quote, exclude_doc=None):
    """References of every passage that contains these quoted words, letter by letter apart from spacing and the style of the marks."""
    return [ref(row) for row in db.execute('select p.page,p.para,p.text,d.label,d.id as doc_id from passages p join documents d on d.id=p.doc_id where d.case_id=? order by d.id,p.page,p.para', (cid,))
            if row['doc_id'] != exclude_doc and said_in(quote, norm(row['text']).lower())]


def cited_at(text, at):
    """The references that stand right behind this place in a text: [(label, page, paragraph)]."""
    m = _REFS.match(text, re.compile(r'[\s.,;:!?*_]*').match(text, at).end())
    return _pointers(m[0]) if m else []


def added(answer, case, label):
    """Whether an answer is the message that put this paper into the case or read it again. It holds the text of the file."""
    head, text, _ = (answer or '').partition('\n\nLocal extract · ')
    return bool(text) and head.startswith((f'Added to case “{case}” as {label} ', f'Already in case “{case}” as {label} ', f'{label} in case “{case}” was read again',
                                           f'macOS still could not read all of {label} in case “{case}”', f'The original of {label} in case “{case}” was '))


def imported(answer):
    """Whether an answer in a case only says that a file was added, with the text of the file."""
    return '\n\nLocal extract · ' in (answer or '') or bool(re.match(r'(?:Added to case|Already in case) “', answer or ''))
