"""What DENBOX knows by itself about this Mac and this chat when a message comes (docs/COMPCONTROL.md): tasks that wait, apps and documents the person saw, what was done last, and what is possible or not.
From its own records and the names that macOS gives. Nothing is opened, no window and no file is read, nobody is asked, and nothing is written. Each thing has an id of this file, so whoever sorts a message can only
name something that is there. A name that comes from a file or a window is marked `outside`: it is data, never a wish."""
import difflib, hashlib, json, pathlib, re, unicodedata

TURNS = 40      # so many messages back
OPEN, SHOWN, NAME = 4, 12, 120
KINDS = {'pdf': 'pdf', 'text': 'txt md', 'document': 'docx doc odt pages rtf html tex', 'table': 'xlsx xls csv tsv numbers ods', 'slides': 'pptx ppt key odp', 'picture': 'png jpg jpeg gif heic webp tiff svg', 'film': 'mp4 mov', 'sound': 'wav mp3 m4a aiff', 'code': 'json zip'}
WORDS = [(k, re.compile(r'(?<!\w)(?:%s)(?!\w)' % w, re.I)) for k, w in (
    ('pdf', r'pdfs?'), ('table', r'tables?|sheets?|spread ?sheets?|excel|csv|tabellen?|xlsx|तालिका|शीट'), ('slides', r'slides?|decks?|presentations?|präsentation(?:en)?|folien?|power ?point|keynote|प्रस्तुति'),
    ('picture', r'pictures?|images?|photos?|bild(?:er)?|fotos?|grafik|तस्वीर|फोटो|tasveer'), ('film', r'films?|videos?|movies?|वीडियो'), ('sound', r'sounds?|audio|recordings?|aufnahmen?'), ('document', r'documents?|docs?|letters?|reports?|dokumente?n?|briefe?|berichte?|word|दस्तावेज़?|dastavez'),
    ('', r'files?|datei(?:en)?|attachments?|anh[aä]nge?|फ़?ाइल|फाइल'))]
FIRST, LAST = re.compile(r'(?<!\w)(?:first|erste[nrs]?|पहल[ाीे]|pehl[aie])(?!\w)', re.I), re.compile(r'(?<!\w)(?:last|latest|newest|letzte[nrs]?|neueste[nrs]?|आखिरी|aakhri)(?!\w)', re.I)
RUN = dict(stopped='cancelled', failed='failed', interrupted='unknown', running='executing')


def clean(text, most=NAME):
    """A name on one line, without characters that nobody sees."""
    return ' '.join(''.join(' ' if c in '\n\r\t' else c for c in unicodedata.normalize('NFC', str(text)) if c in '\n\r\t' or unicodedata.category(c)[0] != 'C').split())[:most]


def app_id(bundle):
    i = 'app:' + str(bundle)
    return i if re.fullmatch(r'[\w:.-]{1,60}', i, re.A) else 'app:' + hashlib.sha256(str(bundle).encode()).hexdigest()[:24]


def _read(text, kind):
    try: v = json.loads(text or '')
    except (ValueError, RecursionError): return kind()
    return v if isinstance(v, kind) else kind()


def sort_of(name):
    """What a file is, by the end of its name, as a person would say it."""
    end = pathlib.PurePath(str(name)).suffix.lower().lstrip('.'); return next((k for k, v in KINDS.items() if end in v.split()), 'file')


def result(state, steps, acts=()):
    """The state of a finished task, from what its steps recorded; acts: from the ledger, which counts more. Done is confirmed only if each step that can change something was seen to work; the words of the model are no proof."""
    got = [r.get('state') for s in steps if isinstance(s, dict) and isinstance(r := s.get('receipt'), dict)]
    if acts: got = ['verified' if a['state'] == 'confirmed' else 'canceled' if a['state'] == 'cancelled' or a['state'] == 'failed' and (a.get('proof') or {}).get('kind') == 'unsent' else 'failed' if a['state'] == 'failed' else 'unknown' for a in acts]
    if 'unknown' in got: return 'unknown'
    if state != 'done': return RUN.get(state, 'unknown') if state in RUN and state != 'stopped' else 'cancelled' if state == 'stopped' and 'verified' not in got else 'unknown'
    return 'confirmed' if 'verified' in got and all(g in ('verified', 'canceled', 'declined') for g in got) else 'unknown'


def situation(db, room, apps=(), front='', live=None, act='', window='', message='', proposed=lambda name: name, there=lambda name: True, acts=lambda run, since: ()):
    """dict(open, shown, last, can, refused, ids). db: the history, only read. apps: known() of compcontrol.py, with `open` for those that run. front: the bundle of the app in front. live: the task that runs now, dict(id, waiting).
    act, window: why no task may start and no window may be read now, or ''. way: which part of the host goes on with a thing: 'act' (a task in an app), 'window' (reading one), 'document' (showing a file beside the chat). message: only used to add apps whose name it holds, also misspelt. proposed: the name a file of DENBOX is saved under. there: whether that file is still there. acts: what the ledger (ledger.py) says of a task that began then.
    ids: what stands behind each id, for the host alone; it never goes to a model."""
    rows = db.execute('select id,question,files,kind,stats,attached,response from turns where room=? and active=1 order by slot desc,id desc limit ?', (room, TURNS + 1)).fetchall()
    now = 1 if rows and rows[0][6] is None and not _read(rows[0][4], dict).get('run') else 0   # the message itself, if it is stored already
    open_, seen, last, ids = [], [], None, {}; by = {a['bundle']: a for a in apps if a.get('bundle')}
    def show(i, behind, **v):
        if i in ids: return
        ids[i] = behind; seen.append(dict(id=i, **v))
    def an_app(b, age, note=''):
        if (a := by.get(b)) and not a.get('why'): show(app_id(b), dict(kind='app', bundle=b), kind='app', way='act', name=clean(a['name']), note=note or ('in front' if b == front else 'open' if a.get('open') else ''), age=age)
    runs = [(n, r, _read(r[4], dict)) for n, r in enumerate(rows)]; numbers = [s['run'] for _, _, s in runs if type(s.get('run')) is int]
    before = next((r[0] for n, r, s in runs if n >= now and not (isinstance(s.get('chat'), dict) and s['chat'].get('asks'))), None)   # the message before this one, without questions back
    did = {r[0]: r[1:] for r in db.execute('select id,task,mode,state,steps,saved,started from agent_runs where id in (%s)' % ','.join('?' * len(numbers)), numbers)} if numbers else {}
    for n, (turn, question, files, kind, stats, attached, answer), s in runs:
        age = max(0, n - now); card = s.get('comp'); run = s.get('run')
        if isinstance(card, dict) and card.get('needs') and len(open_) < OPEN:
            i = 'card:%d' % turn; ids[i] = dict(kind='card', turn=turn); open_.append(dict(id=i, kind='task', way='act', name=clean(card.get('text') or question), age=age, waits=True, needs=str(card['needs']), words=[['Go on', 'go'], ['Answer as a message', 'cancel']]))
        elif isinstance(card, dict) and card.get('left') and card['left'] == before and card.get('text') and len(open_) < OPEN:   # given up with the message before: one word takes it up again
            i = 'card:%d' % turn; ids[i] = dict(kind='card', turn=turn); open_.append(dict(id=i, kind='task', way='act', name=clean(card['text']), age=0, waits=False, state='left', words=[]))
        if isinstance(card, dict):
            for b in filter(None, [card.get('app'), *(a.get('bundle') for a in card.get('apps') or [] if isinstance(a, dict))]): an_app(b, age, 'on the card')
        if type(run) is int and run in did:
            task, mode, state, steps, saved, since = did[run]; i = 'task:%d' % run; on = bool(live) and live.get('id') == run
            if on:
                w = live.get('waiting') or {}; ids[i] = dict(kind='task', run=run, turn=turn)
                if len(open_) < OPEN: open_.append(dict(id=i, kind='task', way='act', name=clean(task), age=age, waits=bool(w), words=[*([[clean(w['yes'], 40), 'go']] if w.get('yes') else []), ['Stop', 'cancel']]))
            elif mode != 'Chat' and last is None:
                ids[i] = dict(kind='task', run=run, turn=turn, app=s.get('app') or '', task=task); last = dict(id=i, kind='task', way='act', name=clean(task), mode=mode, app=app_id(s['app']) if s.get('app') else '', state=result(state, _read(steps, list), acts(run, since or 0)), age=age)
            if s.get('app'): an_app(s['app'], age)
            for k, f in enumerate(_read(saved, list)[:SHOWN]):
                if isinstance(f, dict) and f.get('after') and not f.get('undone'): show('saved:%d.%d' % (run, k), dict(kind='saved', run=run, path=f.get('path')), kind='document', way='document', name=clean(pathlib.PurePath(str(f.get('path'))).name), note='%s, %s by a task' % (sort_of(f.get('path')), 'changed' if f.get('existed') else 'made'), age=age, outside=True)
        given = {a['file']: a for a in _read(attached, list) if isinstance(a, dict) and isinstance(a.get('file'), str)}
        for k, f in enumerate(_read(files, list)):
            if not isinstance(f, str) or len(seen) >= SHOWN * 2 or not there(f): continue
            a = given.get(f); show('doc:%d.%d' % (turn, k), dict(kind='doc', turn=turn, file=f), kind='document', way='document', name=clean(a.get('name') or f if a else proposed(f)), note='%s, %s' % (sort_of(a.get('name') or f if a else f), 'attached by the person' if a else 'made by DENBOX'), age=age, **(dict(outside=True) if a else {}))
    for a in alike(message, apps): an_app(a['bundle'], 0, 'named in the message') if app_id(a['bundle']) not in ids else None
    for a in sorted((a for a in apps if a.get('open')), key=lambda a: a['bundle'] != front)[:4]: an_app(a['bundle'], 0)
    named = [x for x in seen if x.get('note') == 'named in the message']; seen = [*named, *sorted((x for x in seen if x not in named), key=lambda x: x['age'])][:SHOWN]; kept = {x['id'] for x in [*seen, *open_, *([last] if last else [])]}
    if last and last['app']: ids.setdefault(last['app'], dict(kind='app', bundle=ids[last['id']]['app'])); kept.add(last['app'])
    return dict(open=open_, shown=seen, last=last, can=[*(w for w, no in (('act', act), ('window', window)) if not no), *(['document'] if any(x['kind'] == 'document' for x in seen) else [])], refused={w: no for w, no in (('act', act), ('window', window)) if no}, ids={k: v for k, v in ids.items() if k in kept})


def alike(message, apps, most=3):
    """The apps whose name stands in a message, also misspelt (“spotfy”, “notizn”). Only a hint: a word such as “notes” may mean something else."""
    words = re.findall(r'[\w+.]+', unicodedata.normalize('NFC', str(message)).casefold())[:60]; out = []
    if not words: return out
    runs = {n: {' '.join(words[i:i + n]) for i in range(len(words) - n + 1)} for n in (1, 2, 3)}
    for a in apps:
        best = 0
        for name in a.get('names') or [a['name']]:
            w = name.casefold(); have = runs.get(len(w.split()), ())
            if w in have: best = 1; break
            if len(w) > 4:
                for h in have:
                    if abs(len(h) - len(w)) < 3 and h[:1] == w[:1] and (r := difflib.SequenceMatcher(None, h, w)).real_quick_ratio() > .82 and r.quick_ratio() > .82: best = max(best, r.ratio() if r.ratio() > .82 else 0)
        if best: out.append((best, a))
    return [a for _, a in sorted(out, key=lambda x: -x[0])[:most]]


def meant(message, now):
    """The documents that words such as “that document”, “die letzte Tabelle” or “the pdf” can mean, out of situation(): a list of ids, best first. One id: it is certain. Several: the person has to say which. None: no document is named or there is none."""
    text = unicodedata.normalize('NFC', str(message)); docs = [x for x in now['shown'] if x['kind'] == 'document']; low = text.casefold()
    if named := [x['id'] for x in docs if len(x['name']) > 3 and (x['name'].casefold() in low or len(pathlib.PurePath(x['name']).stem) > 3 and re.search(r'(?<!\w)%s(?!\w)' % re.escape(pathlib.PurePath(x['name']).stem.casefold()), low))]: return named
    kind = next((k for k, r in WORDS if r.search(text)), None)
    if kind is None: return []
    fit = [x for x in docs if not kind or (k := x['note'].split(',')[0]) == kind or kind == 'document' and k in ('pdf', 'text')] or ([] if kind not in ('', 'document') else docs)
    if len(fit) > 1 and FIRST.search(text): return [max(fit, key=lambda x: x['age'])['id']] if len([x for x in fit if x['age'] == max(y['age'] for y in fit)]) == 1 else [x['id'] for x in fit]
    near = [x for x in fit if x['age'] == min(y['age'] for y in fit)]
    if kind == 'document' and docs[0]['age'] < near[0]['age']: near.append(docs[0])   # “that document” is also said of a table: if one came later, both can be meant
    return [x['id'] for x in near]
