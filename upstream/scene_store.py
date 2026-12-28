"""3D scenes in the history, and the messages about them between the page and the app, for both apps. A scene belongs to a chat; every save of it is
a new revision, and restore adds one more, so nothing is rewritten. Pictures, models and point clouds are kept once for each scene, by the SHA-256 of
their bytes, and a revision only names them. The page sends one op with its data as a JSON string; handle() checks it, saves in one transaction, and
gives back the dicts for the page: {'scene': {list | view | saved | revisions | error}}. A scene is only data here: its form, size and numbers are
checked, and nothing of it is ever run. This opens no file, shows no window and loads no model: the app does that. All of it is called on the
store's own thread. Standard library only.

view: {id, title, rev, updated, linked, state, assets: {sha256: base64}, missing: [sha256]}. The assets of the state itself carry no bytes.
error: {kind: 'refused' | 'conflict' | 'full', message, op}. With a conflict comes the view of the scene as it is now. full: the files of earlier states
leave no room for a new one; saved as a new scene it has room again."""
import base64, binascii, contextlib, hashlib, json, math, re, sqlite3, time, traceback

SCHEMA = 1
MB = 1 << 20
STATE, ASSET, ASSETS, HISTORY, FILE = 4 * MB, 32 * MB, 96 * MB, 384 * MB, 256 * MB   # bytes: a scene without its assets, one asset, all assets that a state uses, those of all states of a scene together, a saved file
# scene/model.mjs has the same limits or narrower ones (LIMITS), so that what the page accepts can be saved
DEPTH, VALUES, TEXT = 24, 400_000, 65_536   # how deep a scene may go, how many values it holds, how long one text in it is
MOST = dict(objects=2000, materials=500, lights=64, assets=256, links=500, tracks=500, keys=5000)
KINDS = {'mesh', 'curve', 'points', 'csg', 'patch', 'group'}
PROMPT = 40_000   # characters for the model
# op: (keys that its data must have, keys that it may have, whether it needs the revision the page was showing). 'ask' and 'stop' belong to the app, which has the model
OPS = {'list': ((), (), False), 'create': (('title', 'state'), ('linked', 'assets'), False), 'open': ((), (), False), 'save': (('state', 'kind'), ('assets',), True), 'revisions': ((), (), False),
       'restore': (('rev',), (), True), 'checkpoint': (('label',), (), True), 'rename': (('title',), (), False), 'delete': ((), (), False)}
FORMATS = {'png': ('.png', b'\x89PNG\r\n\x1a\n'), 'glb': ('.glb', b'glTF'), 'frames': (' frames.zip', b'PK\x03\x04'), 'scene': ('.denbox-scene.json', b'{')}
IMPORTS = ('glb', 'ply', 'xyz', 'png', 'jpg', 'jpeg', 'json')   # json: a whole scene, as export_bytes writes it
WHOLE = STATE + ASSETS * 4 // 3 + MB   # bytes of such a file, with its assets in it
ODD = 'This scene cannot be read. It was left as it is.'


class Refused(Exception):
    """Nothing was changed. The text says why."""


class Conflict(Refused):
    """The scene is no longer at the revision that the change was made for."""


class Full(Refused):
    """The files of the earlier states of this scene leave no room for another."""


@contextlib.contextmanager
def _write(db):
    if db.in_transaction: db.commit()
    db.execute('begin immediate')
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback(); raise


# ---- what may come in ----

def _whole(v): return type(v) is int and 0 < v < 1 << 62


def _never(v): raise ValueError('not a number')


def _json(text): return json.loads(text, parse_constant=_never)   # Python alone would take NaN and Infinity


def _data(data, need, may):
    if data is None or data == '': data = '{}'
    if not isinstance(data, str) or len(data) > ASSETS * 4 // 3 + 2 * STATE: raise ValueError('This request cannot be read.' if not isinstance(data, str) else 'This is too large to be kept.')
    try: d = _json(data)
    except (ValueError, RecursionError): raise ValueError('This request cannot be read.') from None
    if not isinstance(d, dict) or set(need) - set(d) or set(d) - set(need) - set(may): raise ValueError('This request cannot be read.')
    return d


def _line(v, most, what):
    """One line of text from the person."""
    v = ' '.join(re.sub(r'[\x00-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069]', ' ', v).split())[:most].strip() if isinstance(v, str) else ''
    try: v.encode('utf-8')   # half a surrogate pair cannot be kept
    except UnicodeEncodeError: v = ''
    if not v: raise ValueError(what)
    return v


def _bytes(sha, text):
    """The size of an asset, if the text is what its SHA-256 says."""
    if not isinstance(sha, str) or not re.fullmatch('[0-9a-f]{64}', sha) or not isinstance(text, str): raise ValueError('A file of this scene cannot be read. Nothing was saved.')
    if len(text) > ASSET * 4 // 3 + 4: raise ValueError('A file of this scene is larger than %d MB. Nothing was saved.' % (ASSET // MB))
    try: raw = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError): raw = b''
    if not raw or hashlib.sha256(raw).hexdigest() != sha: raise ValueError('A file of this scene did not arrive whole. Nothing was saved.')
    return len(raw)


def _bounded(state):
    """Refuses a scene that is too deep or too large, and numbers that are none."""
    count, todo = 0, [(state, 1)]
    while todo:
        v, deep = todo.pop(); count += 1
        if count > VALUES or deep > DEPTH: raise ValueError('This scene is too large to be kept. Nothing was saved.')
        if isinstance(v, dict):
            if '__proto__' in v: raise ValueError('This scene cannot be read. Nothing was saved.')
            todo += [(k, deep) for k in v]; todo += [(x, deep + 1) for x in v.values()]
        elif isinstance(v, list): todo += [(x, deep + 1) for x in v]
        elif isinstance(v, str):
            if len(v) > TEXT: raise ValueError('A text in this scene is too long. Nothing was saved.')
        elif type(v) is float and not math.isfinite(v) or type(v) is int and abs(v) > 1 << 53: raise ValueError('A number in this scene is out of range. Nothing was saved.')


def _checked(state):
    """The scene as it is stored, as text, and the assets whose bytes stood in it: (text, {sha256: base64}). What each value means is up to scene/model.mjs."""
    def need(ok):
        if not ok: raise ValueError('This scene cannot be read. Nothing was saved.')
    need(isinstance(state, dict) and type(state.get('schema')) is int and state['schema'] > 0)
    if state['schema'] > SCHEMA: raise Refused('This scene was made by a newer version of DENBOX AI. It was left as it is.')
    state = dict(state); inside = {}
    for key in ('objects', 'materials', 'lights', 'camera', 'anim', 'assets'): need(isinstance(state.setdefault(key, {}), dict))
    need(isinstance(state.setdefault('links', []), list) and isinstance(state.get('name', ''), str) and isinstance(state['anim'].get('tracks', []), list))
    need(isinstance(state.get('look', {}), dict))   # scenes from before it have none; scene/model.mjs gives them the usual look
    tracks = state['anim'].get('tracks', [])
    for key, held in (*((k, state[k]) for k in ('objects', 'materials', 'lights', 'assets', 'links')), ('tracks', tracks)):
        if len(held) > MOST[key]: raise ValueError('This scene has more than %d %s. Nothing was saved.' % (MOST[key], key))
        need(all(isinstance(v, dict) for v in (held.values() if isinstance(held, dict) else held)))
    need(all(isinstance(t.get('keys', []), list) and len(t.get('keys', [])) <= MOST['keys'] for t in tracks))
    assets = {}
    for key, a in state['assets'].items():
        need(isinstance(a.get('type', ''), str) and isinstance(a.get('sha256'), str) and re.fullmatch('[0-9a-f]{64}', a['sha256']))
        if a.get('bytes'): inside[a['sha256']] = a['bytes']
        assets[key] = {k: v for k, v in a.items() if k != 'bytes'}
    state['assets'] = assets; _bounded(state)
    up = {}
    for i, o in state['objects'].items():
        need(o.get('kind') in KINDS if isinstance(o.get('kind'), str) else False); up[i] = o.get('parent')
        need(up[i] is None or isinstance(up[i], str))
    clear = set()   # objects whose parents end somewhere
    for i in up:
        way = set()
        while i in up and i not in clear:
            if i in way: raise ValueError('An object of this scene is inside itself. Nothing was saved.')
            way.add(i); i = up[i]
        clear |= way
    try: text = json.dumps(state, ensure_ascii=False, allow_nan=False, separators=(',', ':')); size = len(text.encode('utf-8'))
    except (ValueError, RecursionError): need(False)
    if size > STATE: raise ValueError('This scene is too large to be kept. Nothing was saved.')
    return text, inside


# ---- the history ----

def _head(db, sid):
    row = db.execute('select s.id,s.room,s.project,s.schema,s.title,s.head,s.updated from scenes s join rooms r on r.id=s.room where s.id=? and r.trashed=0', (sid,)).fetchone()
    if not row: raise Refused('That scene is no longer available.')
    row = dict(zip(('id', 'room', 'project', 'schema', 'title', 'head', 'updated'), row))
    if type(row['schema']) is not int or row['schema'] > SCHEMA: raise Refused('This scene was made by a newer version of DENBOX AI. It was left as it is.')
    return row


def check(db, room, sid, base=None):
    """The scene, if it is one of this chat, and at revision `base` if one is given."""
    if not _whole(sid): raise Refused('That scene is no longer available.')
    row = _head(db, sid)
    if row['room'] != room: raise Refused('That scene belongs to another chat.')
    if base is not None and base != row['head']: raise Conflict('The scene has changed since this was shown. Nothing was changed.')
    return row


def _text(db, sid, rev):
    """A revision as text, checked again: a backup can come from anywhere."""
    row = db.execute('select state from scene_revisions where id=? and scene=?', (rev, sid)).fetchone()
    if not row: raise Refused('That point in the history of the scene is not there.')
    try: return _checked(_json(row[0]))[0]
    except (ValueError, TypeError, RecursionError): raise Refused(ODD) from None


def _uses(text): return {a['sha256'] for a in json.loads(text)['assets'].values()}


def _keep(db, sid, text, given, before=''):
    """Stores the assets that this scene does not have yet. before: the state that was saved last; what was missing there already does not hold up a save.
    Only what this state uses counts against the limit: files of earlier states stay for going back to them.
    So do they against a wider limit of their own (HISTORY)."""
    have = dict(db.execute('select sha256,size from scene_assets where scene=?', (sid,))); uses = _uses(text)
    for sha in sorted(uses - set(have)):
        if sha in given:
            have[sha] = _bytes(sha, given[sha])
            db.execute('insert into scene_assets(scene,sha256,size,bytes,added) values(?,?,?,?,?)', (sid, sha, have[sha], given[sha], time.time()))
        elif not before or sha not in _uses(before): raise Refused('A file of this scene is missing. Nothing was saved.')
    if sum(have.get(sha, 0) for sha in uses) > ASSETS: raise Refused('The files of this scene are larger than %d MB together. Nothing was saved.' % (ASSETS // MB))
    if sum(have.values()) > HISTORY: raise Full('The earlier states of this scene hold files that it no longer uses, and together they are larger than %d MB. Nothing was saved. Saved as a new scene, it has room again; this one stays with its history.' % (HISTORY // MB))


def _add(db, sid, parent, kind, text):
    rev = db.execute('insert into scene_revisions(scene,parent,at,kind,state) values(?,?,?,?,?)', (sid, parent, time.time(), kind, text)).lastrowid
    db.execute('update scenes set head=?,schema=?,updated=? where id=?', (rev, SCHEMA, time.time(), sid))
    return rev


def _assets(d):
    given = d.get('assets') or {}
    if not isinstance(given, dict) or len(given) > MOST['assets']: raise ValueError('This request cannot be read.')
    return given


def create(db, room, title, state, linked=None, assets=()):
    title = _line(title, 80, 'Give the scene a name.'); text, inside = _checked(state)
    with _write(db):
        chat = db.execute('select temp from rooms where id=? and trashed=0', (room,)).fetchone()
        if not chat: raise Refused('That conversation is no longer available.')
        if chat[0]: raise Refused('A temporary chat cannot hold a scene.')   # it is in no backup, and backup.py does not take scenes out of one
        if linked is not None:
            home = db.execute('select room from linked where id=?', (linked,)).fetchone() if _whole(linked) else (None,)
            if home and home[0] != room: raise Refused('That project belongs to another chat.')
            if not home: linked = None   # the project was deleted after the scene was made from it; the scene can still be kept
        sid = db.execute('insert into scenes(room,project,schema,title,head,updated) values(?,?,?,?,0,?)', (room, linked, SCHEMA, title, time.time())).lastrowid
        _keep(db, sid, text, {**inside, **dict(assets)}); _add(db, sid, None, 'create', text)
    return sid


def scenes(db, room):
    return [dict(id=i, title=t, updated=u, linked=p) for i, t, u, p in db.execute(
        'select s.id,s.title,s.updated,(select id from linked where id=s.project and room=s.room) from scenes s join rooms r on r.id=s.room where s.room=? and r.trashed=0 order by s.updated desc,s.id desc', (room,))]


def save(db, room, sid, base, state, kind, assets=()):
    """The new head. A scene that is as it was gives no new revision."""
    text, inside = _checked(state)
    with _write(db):
        check(db, room, sid, base); before = _text(db, sid, base)
        if text == before: return base
        _keep(db, sid, text, {**inside, **dict(assets)}, before)
        return _add(db, sid, base, kind, text)


def revisions(db, sid):
    """The last 300 and all that have a name, newest first."""
    _head(db, sid)
    return [dict(rev=i, parent=p, kind=k, label=l or '', named=bool(n), at=at) for i, p, k, l, n, at in db.execute(
        'select id,parent,kind,label,named,at from scene_revisions where scene=?1 and (named=1 or id in (select id from scene_revisions where scene=?1 order by id desc limit 300)) order by id desc', (sid,))]


def restore(db, room, sid, base, rev):
    """An earlier state as a new revision: what came after it stays in the history."""
    with _write(db):
        check(db, room, sid, base)
        return _add(db, sid, base, 'restore', _text(db, sid, rev))


def view(db, room, sid):
    row = check(db, room, sid); text = _text(db, sid, row['head']); uses = _uses(text); assets = {}
    for sha in uses:
        got = db.execute('select bytes from scene_assets where scene=? and sha256=?', (sid, sha)).fetchone()
        with contextlib.suppress(ValueError):
            if got: _bytes(sha, got[0]); assets[sha] = got[0]
    linked = db.execute('select id from linked where id=? and room=?', (row['project'], room)).fetchone()
    return dict(id=sid, title=row['title'], rev=row['head'], updated=row['updated'], linked=linked and linked[0], state=json.loads(text), assets=assets, missing=sorted(uses - set(assets)))


def _drop(db, where, value):
    for table in ('scene_revisions', 'scene_assets'): db.execute('delete from %s where scene in (select id from scenes where %s=?)' % (table, where), (value,))
    db.execute('delete from scenes where %s=?' % where, (value,))


def delete_rooms(db, rooms):
    """Removes the scenes of these chats. It does not commit: they go in the same commit as their chats (Store.purge)."""
    for room in rooms: _drop(db, 'room', room)


# ---- the messages ----

def failed(db, room, sid, e, op=None):
    """The dicts for the page when something was refused. The page waits for an answer to every change, so a failure of any kind is one."""
    if not isinstance(e, (Refused, ValueError)):
        traceback.print_exception(e)
        e = Refused('This could not be saved. Check that there is free space on the disk, then try again.' if isinstance(e, (sqlite3.Error, OSError)) else 'This could not be done.')
    out = {'error': {'kind': 'conflict' if isinstance(e, Conflict) else 'full' if isinstance(e, Full) else 'refused', 'message': str(e), 'op': op if isinstance(op, str) else None}}
    if isinstance(e, Conflict):
        with contextlib.suppress(Exception): out['view'] = view(db, room, sid)
    return [{'scene': out}]


def handle(db, room, op, data=None, base=None, sid=None):
    """The dicts for the page for one op."""
    try: return [{'scene': _handle(db, room, op, data, base, sid)}]
    except Exception as e: return failed(db, room, sid, e, op)


def _handle(db, room, op, data, base, sid):
    if not isinstance(op, str) or op not in OPS: raise ValueError('This request is not known.')
    need, may, based = OPS[op]; d = _data(data, need, may)
    every = lambda: {'list': {'room': room, 'scenes': scenes(db, room)}}
    if op == 'list': return every()
    if op == 'create': return {'view': view(db, room, create(db, room, d['title'], d['state'], d.get('linked'), _assets(d)))}
    if based and not _whole(base): raise ValueError('This request does not say what it was made for.')
    check(db, room, sid, base if based else None)
    if op == 'open': return {'view': view(db, room, sid)}
    if op == 'save':
        if not isinstance(d['kind'], str) or not re.fullmatch('[a-zA-Z][a-zA-Z0-9_-]{0,31}', d['kind']): raise ValueError('This request cannot be read.')
        rev = save(db, room, sid, base, d['state'], d['kind'], _assets(d))
        return {'saved': {'id': sid, 'rev': rev, 'base': base, 'updated': _head(db, sid)['updated']}}
    if op == 'revisions': return {'revisions': {'id': sid, 'rev': _head(db, sid)['head'], 'list': revisions(db, sid)}}
    if op == 'restore':
        if not _whole(d['rev']): raise ValueError('That point in the history of the scene is not there.')
        restore(db, room, sid, base, d['rev']); return {'view': view(db, room, sid)}
    if op == 'checkpoint':
        label = _line(d['label'], 80, 'Give the checkpoint a name.')
        with _write(db): check(db, room, sid, base); db.execute('update scene_revisions set named=1,label=? where id=? and scene=?', (label, base, sid))
        return {'revisions': {'id': sid, 'rev': base, 'list': revisions(db, sid)}}
    if op == 'rename':
        title = _line(d['title'], 80, 'Give the scene a name.')
        with _write(db): check(db, room, sid); db.execute('update scenes set title=? where id=?', (title, sid))
        return every()
    with _write(db): check(db, room, sid); _drop(db, 'id', sid)
    return every()


def ask_of(data):
    """The text for the model of this computer, from the data of 'ask'. The page makes it (scene/model.mjs, editPrompt) and checks the reply (parseEdits)."""
    text = _data(data, ('prompt',), ())['prompt']
    try:
        if not isinstance(text, str) or not text.strip() or len(text.encode('utf-8')) > PROMPT * 4 or len(text) > PROMPT: raise ValueError
    except ValueError: raise ValueError('Say what should change, in fewer words.') from None
    return text


def _exported(raw):
    """Refuses a file that is not a whole scene with everything it uses in it."""
    try: scene = _json(raw.decode('utf-8'))
    except (ValueError, RecursionError): raise ValueError('This scene cannot be read. Nothing was saved.') from None
    text, inside = _checked(scene)
    for sha in inside: _bytes(sha, inside[sha])
    if _uses(text) - set(inside): raise ValueError('A file of this scene is missing. Nothing was saved.')


def imported(sid, name, raw):
    """What the page gets of a file that was chosen: its last name, its kind by its first bytes, and the bytes. scene/codec.mjs and points.mjs read it."""
    name = re.split(r'[\\/]', str(name))[-1]; ext = name.rpartition('.')[2].lower(); most = WHOLE if ext == 'json' else ASSET
    if len(raw) > most: raise ValueError('This file is larger than %d MB.' % (most // MB))
    if ext == 'json': _exported(raw)
    kind = 'glb' if raw[:4] == b'glTF' else 'png' if raw[:8] == FORMATS['png'][1] else 'jpg' if raw[:3] == b'\xff\xd8\xff' else 'ply' if re.match(rb'ply\r?\n', raw) else ''
    if ext == 'json': kind = 'json'
    if not kind and ext == 'xyz' and raw.strip():
        with contextlib.suppress(UnicodeDecodeError):
            if '\0' not in raw.decode('utf-8'): kind = 'xyz'
    if not kind or kind != ext.replace('jpeg', 'jpg'): raise ValueError('“%s” is not a GLB, PLY, XYZ, PNG or JPEG file or a DENBOX scene that can be read.' % _line(name, 80, 'This file cannot be read.'))
    return {'scene': {'imported': {'id': sid, 'name': _line(name, 120, 'This file has no name.'), 'type': kind, 'size': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': base64.b64encode(raw).decode()}}}


def export_bytes(db, room, sid, format, data):
    """(filename, bytes) of a file that the page made from this scene. The page says which kind; the name comes from the title, the place from the person."""
    row = check(db, room, sid)
    if not isinstance(format, str) or format not in FORMATS: raise ValueError('This kind of file cannot be made.')
    if db.execute("select 1 from rooms where id=? and local like 'mended%'", (room,)).fetchone(): raise Refused('This chat was not allowed to leave this computer yet.')   # store.held()
    if not isinstance(data, str) or len(data) > FILE * 4 // 3 + 4: raise ValueError('This file is larger than %d MB. Choose a smaller size or a shorter interval.' % (FILE // MB))
    try: raw = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError): raw = b''
    end, begins = FORMATS[format]
    if not raw.startswith(begins): raise ValueError('The file did not arrive whole. Nothing was saved.')
    if format == 'scene':
        _exported(raw)
    name = re.sub(r'[\\/:*?"<>|]', ' ', row['title']).strip(' .') or 'Scene'
    return ' '.join(name.split())[:80] + end, raw
