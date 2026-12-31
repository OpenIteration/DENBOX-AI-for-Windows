"""Examples that the owner collects to train a personal version. A set begins empty. Nothing comes into it by itself: not a thumbs-up, a note, a chat, a document or a task. A row counts only
after it was looked at and approved, with a sentence about the right to use it, and only while the owner has not taken the consent back. All of it stays in lab/datasets on this Mac."""
import collections, hashlib, json, os, pathlib, re, runpy, secrets, threading, time, unicodedata, zlib
P = pathlib.Path
REDACT = runpy.run_path(str(P(__file__).resolve().with_name('redact.py')))
FILE, ROWS, TEXT, TURNS, SETS = 50 * 2**20, 20000, 60000, 40, 200   # most bytes of a file, rows of a set, letters of a message, messages of a row, sets
ROLES, SPLITS, ENOUGH = ('system', 'user', 'assistant'), ('train', 'valid', 'test'), 20   # ENOUGH: rows held back before a result says anything about quality
PHONE = re.compile(r'(?<![\w.])\+?\d[\d ()/-]{8,18}\d(?![\w.])'); IBAN = re.compile(r'\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b')


class Refused(ValueError):
    """The text is for the owner."""


def digest(v): return hashlib.sha256(json.dumps(v, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
def plain(s): return re.sub(r'\W+', ' ', unicodedata.normalize('NFKC', s).casefold()).strip()


def messages(v):
    """The conversation of one row, checked. Raises Refused with the reason and none of the content."""
    if not isinstance(v, list) or not 2 <= len(v) <= TURNS: raise Refused('it is not a list of 2 to %d messages' % TURNS)
    out = []
    for m in v:
        if not isinstance(m, dict) or set(m) != {'role', 'content'}: raise Refused('a message has something else than a role and a text')
        if m['role'] not in ROLES: raise Refused('a message has an unknown role')
        if not isinstance(m['content'], str) or not m['content'].strip(): raise Refused('a message is empty or no text')
        if len(m['content']) > TEXT: raise Refused('a message is longer than %s characters' % format(TEXT, ','))
        try: m['content'].encode('utf-8')
        except UnicodeEncodeError: raise Refused('a message holds broken characters')
        if '\0' in m['content']: raise Refused('a message holds broken characters')
        out.append(dict(role=m['role'], content=m['content']))
    roles = [m['role'] for m in out]; roles = roles[1:] if roles[0] == 'system' else roles
    if roles != ['user', 'assistant'] * (len(roles) // 2) or not roles: raise Refused('question and answer do not take turns, or the last message is not the answer')
    return out


def findings(row):
    """What the owner should look at before this row is used. The value itself is not repeated."""
    text = '\n'.join(m['content'] for m in row); out = [dict(kind='secret', what=x['kind']) for x in REDACT['secrets'](text)]
    if REDACT['_EMAIL'].search(text): out.append(dict(kind='personal', what='an e-mail address'))
    if PHONE.search(text): out.append(dict(kind='personal', what='what looks like a telephone number'))
    if IBAN.search(text): out.append(dict(kind='personal', what='what looks like a bank account'))
    if REDACT['_USERS'].search(text): out.append(dict(kind='personal', what='the name of a home folder'))
    return out


def cleaned(row):
    """The same row without what findings() saw, for the owner to compare. Nothing is changed by this."""
    tidy = lambda s: IBAN.sub('[account removed]', PHONE.sub('[number removed]', REDACT['redact'](s)))
    return [dict(role=m['role'], content=tidy(m['content'])) for m in row]


def sketch(row):
    """The 48 smallest sums of all runs of five letters: two texts that are nearly the same share most of them."""
    s = plain(' '.join(m['content'] for m in row if m['role'] != 'system')); return frozenset(sorted({zlib.crc32(s[i:i + 5].encode()) for i in range(max(1, len(s) - 4))})[:48])


def grouped(rows):
    """Rows that must stay together: nearly the same text, the same source document or the same conversation."""
    up = {r['id']: r['id'] for r in rows}
    def top(i):
        while up[i] != i: up[i] = up[up[i]]; i = up[i]
        return i
    marks, near, family = {}, collections.defaultdict(list), {}
    for r in rows:
        s = marks[r['id']] = sketch(r['messages'])
        for k in sorted(s)[:12]:
            for other in near[k][-40:]:
                if top(other) != top(r['id']) and len(s & marks[other]) >= .6 * min(len(s), len(marks[other])): up[top(r['id'])] = top(other)
            near[k].append(r['id'])
        if r.get('family'): up[top(r['id'])] = top(family.setdefault(r['family'], r['id']))
    out = collections.defaultdict(list)
    for r in rows: out[top(r['id'])].append(r)
    return list(out.values())


def split(rows, seed):
    """Gives each approved row its part: about one tenth of the groups is held back for the test and one tenth for watching the training. The same rows and the same seed give the same
    parts. A row that was held back once stays held back, also when others come."""
    groups = [(digest([seed, min(digest(r['messages']) for r in g)]), g) for g in grouped(rows)]; groups.sort(key=lambda x: x[0]); n = len(groups); want = dict(test=max(1, round(n / 10)), valid=max(1, round(n / 10))) if n >= 3 else {}
    for _, g in groups:
        had = {r.get('split') for r in g}
        if 'test' in had and n >= 3: part = 'test'; want['test'] -= 1
        else: part = None
        for r in g: r['split'] = part; r['group'] = min(x['id'] for x in g)
    for name in ('test', 'valid'):
        for _, g in groups:
            if want.get(name, 0) > 0 and g[0]['split'] is None:
                want[name] -= 1
                for r in g: r['split'] = name
    for _, g in groups:
        for r in g: r['split'] = r['split'] or 'train'
    return rows


class Sets:
    def __init__(self, root='lab/datasets'): self.root, self.lock = P(root), threading.RLock()

    def path(self, i):
        if not isinstance(i, str) or not re.fullmatch(r'D-[0-9a-f]{12}', i): raise Refused('That set of examples is not there.')
        return self.root / (i + '.json')

    def read(self, i):
        p = self.path(i)
        try: v = json.loads(p.read_text(encoding='utf-8'))
        except OSError: raise Refused('That set of examples is not there.')
        except (ValueError, RecursionError): raise Refused('The file of this set of examples is damaged, so it is not used.')
        if not isinstance(v, dict) or v.get('v') != 1 or not isinstance(v.get('rows'), list): raise Refused('The file of this set of examples is damaged, so it is not used.')
        return v

    def write(self, v):
        self.root.mkdir(parents=True, exist_ok=True); os.chmod(self.root, 0o700); os.chmod(self.root.parent, 0o700); p = self.path(v['id']); tmp = p.with_suffix('.tmp'); v['revision'] += 1
        ok = [r for r in v['rows'] if r['state'] == 'approved']
        for r in v['rows']:
            if r['state'] != 'approved' and r.get('split') != 'test': r['split'] = r['group'] = None
        split(ok, v['id'])
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f: json.dump(v, f, ensure_ascii=False); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, p); return v

    # ---- sets
    def new(self, name):
        name = ' '.join(str(name or '').split())[:80]
        if not name: raise Refused('Give the set a name.')
        if self.root.is_dir() and len(list(self.root.glob('D-*.json'))) >= SETS: raise Refused('There are %d sets, the most that are kept. Delete one first.' % SETS)
        with self.lock: return self.view(self.write(dict(v=1, id='D-' + secrets.token_hex(6), name=name, made=round(time.time()), revision=0, consent=dict(given=True, revision=1, at=round(time.time())), rows=[], refused=[], log=[]))['id'])

    def all(self):
        out = []
        for p in sorted(self.root.glob('D-*.json')) if self.root.is_dir() else []:
            try: v = self.read(p.stem); out.append(self.head(v))
            except Refused as e: out.append(dict(id=p.stem, name='A damaged set', bad=str(e)))
        return sorted(out, key=lambda x: x.get('name', '').casefold())

    def head(self, v):
        n = collections.Counter(r['state'] for r in v['rows']); s = collections.Counter(r['split'] for r in v['rows'] if r['state'] == 'approved')
        return dict(id=v['id'], name=v['name'], revision=v['revision'], consent=v['consent'], rows=len(v['rows']), review=n['review'], approved=n['approved'], excluded=n['excluded'], split={k: s[k] for k in SPLITS}, refused=len(v['refused']), enough=s['test'] >= ENOUGH, least=ENOUGH)

    def view(self, i, start=0, only=''):
        v = self.read(i); rows = [r for r in v['rows'] if not only or r['state'] == only]; start = max(0, int(start)); twins = collections.Counter(r['group'] for r in v['rows'] if r.get('group'))
        return dict(self.head(v), start=start, found=len(rows), page=[dict(r, twins=twins.get(r.get('group'), 1) - 1, length=sum(len(m['content']) for m in r['messages'])) for r in rows[start:start + 25]], quarantine=v['refused'][-50:])

    def delete(self, i):
        with self.lock: self.path(i).unlink(missing_ok=True)
        return self.all()

    def consent(self, i, given):
        """Taken back, it counts from this moment: no new training and no going on with an old one."""
        with self.lock: v = self.read(i); v['consent'] = dict(given=given is True, revision=v['consent']['revision'] + 1, at=round(time.time())); self.write(v)
        return self.view(i)

    # ---- rows
    def row(self, m, source, rights, family='', language='', tags=()):
        return dict(id='R-' + secrets.token_hex(6), messages=m, source=str(source)[:200], rights=' '.join(str(rights or '').split())[:300], language=str(language)[:20], tags=[str(t)[:30] for t in tags if isinstance(t, str)][:8], family=str(family)[:200], state='review', why='', found=findings(m), split=None, group=None, made=round(time.time()))

    def bring(self, i, path, rights):
        """A JSONL file the owner chose. What cannot be used is counted with its line and its reason, never with its text."""
        path = P(path)
        if not str(rights or '').strip(): raise Refused('Say first why you may use these examples, for example “I wrote them”.')
        if path.is_symlink() or not path.is_file(): raise Refused('That is not a file.')
        if path.stat().st_size > FILE: raise Refused('This file is larger than %d MB.' % (FILE >> 20))
        with self.lock:
            v = self.read(i); have = {digest(r['messages']) for r in v['rows']}; new = refused = 0
            for n, line in enumerate(path.read_bytes().split(b'\n'), 1):
                if not line.strip(): continue
                why = ''
                try:
                    if len(v['rows']) >= ROWS: raise Refused('the set is full (%s rows)' % format(ROWS, ','))
                    try: x = json.loads(line.decode('utf-8'))
                    except UnicodeDecodeError: raise Refused('it is not UTF-8')
                    except (ValueError, RecursionError): raise Refused('it is not valid JSON')
                    if not isinstance(x, dict) or 'messages' not in x: raise Refused('it has no messages')
                    m = messages(x['messages']); d = digest(m)
                    if d in have: raise Refused('the same example is there already')
                    have.add(d); v['rows'].append(self.row(m, 'File ' + path.name + ', line %d' % n, rights, x.get('source') if isinstance(x.get('source'), str) else '', x.get('language') if isinstance(x.get('language'), str) else '', x.get('tags') if isinstance(x.get('tags'), list) else ())); new += 1
                except Refused as e: why = str(e)
                if why: refused += 1; v['refused'].append(dict(file=path.name[:80], line=n, why=why, at=round(time.time())))
            v['refused'] = v['refused'][-1000:]; self.write(v)
        return dict(self.view(i), new=new, left=refused)

    def add(self, i, m, source, rights, family=''):
        """One corrected answer, chosen by the owner in a chat."""
        if not str(rights or '').strip(): raise Refused('Say first why you may use this example, for example “I wrote it”.')
        try: m = messages(m)
        except Refused as e: raise Refused('This example cannot be used: %s.' % e)
        with self.lock:
            v = self.read(i)
            if len(v['rows']) >= ROWS: raise Refused('This set is full.')
            if digest(m) in {digest(r['messages']) for r in v['rows']}: raise Refused('This example is in the set already.')
            v['rows'].append(self.row(m, source, rights, family)); self.write(v)
        return self.view(i)

    def change(self, i, r, **new):
        """The owner's change of one row. A changed text has to be approved again."""
        with self.lock:
            v = self.read(i); row = next((x for x in v['rows'] if x['id'] == r), None)
            if not row: raise Refused('That example is no longer there.')
            if 'messages' in new:
                try: m = messages(new['messages'])
                except Refused as e: raise Refused('Not saved: %s.' % e)
                if m != row['messages']: row.update(messages=m, found=findings(m), state='review', why='')
            for k in ('rights', 'language'):
                if k in new: row[k] = ' '.join(str(new[k]).split())[:300]
            if 'tags' in new: row['tags'] = [str(t).strip()[:30] for t in new['tags'] if str(t).strip()][:8]
            if 'state' in new:
                if new['state'] not in ('review', 'approved', 'excluded'): raise Refused('That was not understood.')
                if new['state'] == 'approved':
                    if not row['rights']: raise Refused('Say first why you may use this example.')
                    if any(f['kind'] == 'secret' for f in row['found']): raise Refused('This example holds what looks like a password or key. Take it out first.')
                row.update(state=new['state'], why=' '.join(str(new.get('why') or '').split())[:200] if new['state'] == 'excluded' else '')
            self.write(v)
        return next(x for x in self.read(i)['rows'] if x['id'] == r)

    def approve(self, i):
        """Every row that waits and in which nothing was found. The others are looked at one by one."""
        with self.lock:
            v = self.read(i); n = 0
            for r in v['rows']:
                if r['state'] == 'review' and not r['found'] and r['rights']: r['state'] = 'approved'; n += 1
            self.write(v)
        return dict(self.view(i), changed=n)

    def remove(self, i, r):
        with self.lock: v = self.read(i); v['rows'] = [x for x in v['rows'] if x['id'] != r]; self.write(v)
        return self.view(i)

    def export(self, i):
        """The approved rows as JSONL, for a file the owner chooses."""
        return ''.join(json.dumps(dict(messages=r['messages']), ensure_ascii=False) + '\n' for r in self.read(i)['rows'] if r['state'] == 'approved')

    # ---- for a training
    def frozen(self, i):
        """What a training gets: the parts, and a mark that changes with every row, part and consent."""
        v = self.read(i)
        if not v['consent']['given']: raise Refused('You took back your consent for this set, so it is not used.')
        rows = [r for r in v['rows'] if r['state'] == 'approved']; parts = {s: [r for r in rows if r['split'] == s] for s in SPLITS}
        if not parts['train']: raise Refused('This set has no approved example to learn from yet.')
        a = {plain(' '.join(m['content'] for m in r['messages'])) for r in parts['train'] + parts['valid']}
        if any(plain(' '.join(m['content'] for m in r['messages'])) in a for r in parts['test']): raise Refused('An example that is held back also stands in the part to learn from. Exclude one of the two.')   # cannot happen after grouped(), and is looked at all the same
        return dict(id=i, name=v['name'], consent=v['consent']['revision'], mark=digest([v['consent']['revision'], [[r['id'], digest(r['messages']), r['split']] for r in sorted(rows, key=lambda r: r['id'])]]), rows=[r['id'] for r in rows], parts={s: [r['messages'] for r in parts[s]] for s in SPLITS}, enough=len(parts['test']) >= ENOUGH)

    def holds(self, i, mark):
        """Whether a training that began with this mark may go on."""
        try: return self.frozen(i)['mark'] == mark
        except Refused: return False
