"""Checks world.json: the files come out the same everywhere, every expected answer is where it says, and every failure really fails.
   python check.py            says what is wrong, or that all is in order
   python check.py --hashes   writes the SHA-256 of each document into world.json, after its content was changed on purpose

It needs no app, no model and only the standard library. The files are read back with small readers of their own, not with make.py.
right() judges an answer of an app, so that both apps are measured by the same rule."""
import collections, hashlib, io, json, pathlib, re, runpy, sys, xml.etree.ElementTree as ET, zipfile

HERE = pathlib.Path(__file__).resolve().parent
MAKE = runpy.run_path(str(HERE / 'make.py'))
KEYS = {'documents': ({'file', 'sha256'}, {'pages', 'text', 'table', 'sheets', 'slides', 'repeat'}), 'questions': ({'id', 'ask', 'says', 'file', 'page', 'passage'}, {'trap'}),
        'unanswerable': ({'id', 'ask', 'absent'}, {'why'}), 'failures': ({'id', 'file', 'do', 'expect'}, {'from', 'keep', 'why', 'about', 'limit', 'question', 'never'}),
        'chats': ({'id', 'file', 'expect'}, {'data', 'raw', 'about'})}
PAGED = ('.pdf', '.pptx', '.xlsx')   # the others have no fixed pages
FAILS = {'refused': {'damaged', 'wrong_type', 'empty', 'missing'}, 'cut': {None}, 'data': {None}, 'kept': {None}}
flat = lambda text: ' '.join(text.split())


# ---- reading the files back
def words(node, tag): return ''.join(t.text or '' for t in node.iter() if t.tag.endswith('}' + tag))


def read(name, data):
    """The text of each page. Raises an error for a file that is damaged or is not what its name says."""
    ext = pathlib.PurePosixPath(name).suffix
    if not data: raise ValueError('empty')
    if ext in ('.txt', '.csv'): return [data.decode('utf-8')]
    if ext == '.pdf':
        if not data.startswith(b'%PDF-') or not data.rstrip().endswith(b'%%EOF'): raise ValueError('not a whole PDF')
        start = int(re.search(rb'startxref\n(\d+)', data)[1])
        places = [int(n) for n in re.findall(rb'(\d{10}) 00000 n', data[start:])]
        part = lambda n: data[places[n - 1]:data.index(b'endobj', places[n - 1])]
        pages = []
        for kid in re.search(rb'/Kids \[(.*?)\]', part(2))[1].split(b' 0 R')[:-1]:
            stream = part(int(re.search(rb'/Contents (\d+)', part(int(kid)))[1]))
            size, body = int(re.search(rb'/Length (\d+)', stream)[1]), stream.split(b'stream\n', 1)[1]
            if body[size:size + 10] != b'\nendstream': raise ValueError('a wrong length')
            pages.append(re.sub(r'\\(.)', r'\1', ' '.join(re.findall(r'\((.*)\) Tj', body[:size].decode('cp1252')))))
        return pages
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if z.testzip(): raise ValueError('damaged inside')
        tree = lambda n: ET.fromstring(z.read(n))
        if ext == '.docx':
            body = tree('word/document.xml')[0]
            return ['\n'.join(' | '.join(words(c, 't') for c in row) if row is not block else words(block, 't') for block in body for row in ([r for r in block if r.tag.endswith('}tr')] or [block]))]
        main, folder, item = ('xl/workbook.xml', 'xl/', 'sheet') if ext == '.xlsx' else ('ppt/presentation.xml', 'ppt/', 'sldId')
        targets = {r.get('Id'): folder + r.get('Target') for r in tree('%s_rels/%s.rels' % (folder, main.split('/')[1]))}
        order = [targets[e.get('{%s}id' % MAKE['REL'])] for e in tree(main).iter() if e.tag.endswith('}' + item)]   # the order people see, not that of the names
        if ext == '.pptx': return ['\n'.join(words(p, 't') for p in tree(n).iter() if p.tag.endswith('}p')) for n in order]
        shared = [words(s, 't') for s in tree('xl/sharedStrings.xml')]
        value = lambda c: shared[int(words(c, 'v'))] if c.get('t') == 's' else words(c, 'v')
        return ['\n'.join(' | '.join(map(value, row)) for row in tree(n).iter() if row.tag.endswith('}row')) for n in order]


# ---- judging
def right(task, answer, sources):
    """What is wrong with an app's answer, [] if nothing. `sources`: the (file, page) pairs it cited, page None where a file has none.
    `task`: an entry of questions or unanswerable. For the latter only the sources are judged: read the answer yourself."""
    if 'absent' in task: return ['cites a source for something that no document tells'] if sources else []
    has = lambda s: flat(s).casefold() in flat(answer).casefold()
    out = ['does not say ' + ' or '.join(s) for s in ([s] if isinstance(s, str) else s for s in task['says']) if not any(map(has, s))]
    if out and task.get('trap') and has(task['trap']): out.append('gives the outdated ' + task['trap'])
    return out + ([] if (task['file'], task['page']) in sources else ['does not cite %s, page %s' % (task['file'], task['page'])])


def importable(chats):
    """How many chats a file holds, or 'refused': the rules of the chat export, version 1. All or nothing."""
    text = lambda v: isinstance(v, str)
    try: x = json.loads(chats['raw']) if 'raw' in chats else chats['data']
    except ValueError: return 'refused'
    if not isinstance(x, dict) or x.get('format') != 'denbox-chats' or x.get('version', 1) != 1 or not isinstance(x.get('chats'), list): return 'refused'
    for n, c in enumerate(x['chats']):
        if not isinstance(c, dict) or not isinstance(c.get('messages'), list) or not all(isinstance(m, dict) and text(m.get('question')) and text(m.get('answer')) for m in c['messages']): return 'refused'
        if 'parentIndex' in c and not (type(c['parentIndex']) is int and 0 <= c['parentIndex'] < n): return 'refused'
        if any(type(c.get(k, False)) is not bool for k in ('pin', 'fav', 'archive')) or not all(text(c.get(k, '')) for k in ('title', 'project', 'instructions')): return 'refused'
    return len(x['chats'])


# ---- the world
def problems(w):
    out = []
    for part, (must, may) in KEYS.items():
        for x in w[part]:
            if not must <= set(x) <= must | may: out.append('%s: %s has missing or unknown fields' % (part, x.get('id') or x.get('file')))
    if out: return out
    asked = {q['id']: q for q in w['questions']}
    names = [x['id'] for p in ('questions', 'unanswerable', 'failures', 'chats') for x in w[p]] + [d['file'] for d in w['documents']]
    out += ['%s is there %d times' % x for x in collections.Counter(names).items() if x[1] > 1]
    made = MAKE['files'](w)
    if MAKE['files'](w) != made: out.append('two runs give different files')
    pages = {}
    for d in w['documents']:
        if hashlib.sha256(made[d['file']]).hexdigest() != d['sha256']: out.append(d['file'] + ': other bytes than recorded')
        pages[d['file']] = [flat(p) for p in read(d['file'], made[d['file']])]
    everywhere = [(f, n, p) for f, ps in pages.items() for n, p in enumerate(ps, 1)]
    for q in w['questions']:
        here = [(f, n) for f, n, p in everywhere if flat(q['passage']) in p]
        paged = q['file'].endswith(PAGED)
        if here != [(q['file'], q['page'] or 1)] or paged != bool(q['page']): out.append('%s: the passage is on %s' % (q['id'], here or 'no page'))
        text = q['passage'] if not here else pages[q['file']][here[0][1] - 1]
        out += ['%s: the page does not say %s' % (q['id'], s) for s in q['says'] if not any(t in text or t.startswith(('page', 'third page')) for t in ([s] if isinstance(s, str) else s))]
        if 'trap' in q and (q['trap'] in q['passage'] or not any(q['trap'] in p for p in pages[q['file']])): out.append(q['id'] + ': the trap is not in another place of the same file')
    for q in w['unanswerable']:
        out += ['%s: %s says “%s”' % (q['id'], f, a) for a in q['absent'] for f, _, p in everywhere if a.casefold() in p.casefold()]
    for f in w['failures']:
        say = lambda text: out.append('%s: %s' % (f['id'], text))
        data, kind, why = made.get(f['file']), f['expect'], f.get('why')
        if why not in FAILS.get(kind, ()) or not f['do'] or set(f['do']) - {'attach', 'library'}: say('unknown kind of failure'); continue
        if (data is None) != (why == 'missing'): say('the file is there' if data is not None else 'the file is not made')
        if 'from' in f and len(made[f['from']]) <= f['keep']: say('it is a whole copy, not a part')
        if kind == 'refused' and data is not None:
            try: read(f['file'], data); say('the file can be read')
            except Exception: pass   # any error will do: a damaged file fails in many ways
            if (data == b'') != (why == 'empty') or (why == 'damaged') != data.startswith((b'%PDF-', b'PK\x03\x04')): say('it is not ' + why)
        if kind != 'refused' and (f.get('question') not in asked or asked[f['question']]['file'] != f['file']): say('has no question about its file'); continue
        if kind == 'cut' and data.decode('utf-8').find(asked[f['question']]['passage']) < f['limit']: say('the answer is not behind the limit')
        if kind == 'data' and not (f.get('never') and all(n in pages[f['file']][0] and not any(n in p for g, _, p in everywhere if g != f['file']) for n in f['never'])): say('the planted words are not in this file alone')
    out += ['%s: gives %s' % (c['id'], importable(c)) for c in w['chats'] if importable(c) != c['expect']]
    for kind in FAILS: out += [] if any(f['expect'] == kind for f in w['failures']) else ['no failure of the kind ' + kind]
    if set(w['settings']['kept']) & set(w['settings']['ignored']): out.append('a setting is both kept and ignored')
    text = json.dumps(w, ensure_ascii=False)
    out += ['a real address: ' + a for a in re.findall(r'https?://([^/\s"]+)', text) if not a.endswith(('.invalid', '.example', '.test'))]
    out += ['looks like a private detail: ' + a for a in re.findall(r'[\w.+-]+@[\w-]+\.\w+|/Users/\w+|[A-Z]:\\\\+Users|\+\d[\d ]{8,}', text)]
    return out


def main():
    path = HERE / 'world.json'
    w = MAKE['world']()
    if sys.argv[1:] == ['--hashes']:
        text, made = path.read_text('utf-8'), MAKE['files'](w)
        for d in w['documents']: text = text.replace('"file": "%s", "sha256": "%s"' % (d['file'], d['sha256']), '"file": "%s", "sha256": "%s"' % (d['file'], hashlib.sha256(made[d['file']]).hexdigest()))
        path.write_bytes(text.encode('utf-8'))
        w = MAKE['world']()
    bad = problems(w)
    print('\n'.join(bad) or 'PASS shared world: %d documents, %d questions, %d without an answer, %d failures, %d chat files' % tuple(len(w[k]) for k in ('documents', 'questions', 'unanswerable', 'failures', 'chats')))
    return bool(bad)


if __name__ == '__main__': sys.exit(main())
