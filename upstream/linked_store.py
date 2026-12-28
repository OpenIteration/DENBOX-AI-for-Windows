"""Linked projects in the history: a project belongs to a chat, and every change of it is a new revision.

A revision holds the whole state as JSON. A branch points at its newest revision; undo and redo move that pointer, and nothing is rewritten.
Each change is one transaction, made only if the branch still stands where the caller saw it, so a crash or a late result leaves the old state or the new one.
Sources are kept as the text that was read, never as a path. All of this is called on the store's own thread."""
import contextlib, hashlib, json, pathlib, runpy, time

SCHEMA = 1


class Refused(Exception):
    """Nothing was changed. The text says why."""


class Conflict(Refused):
    """The project is no longer at the revision that the change was made for."""


@contextlib.contextmanager
def _write(db):
    if db.in_transaction: db.commit()
    db.execute('begin immediate')
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback(); raise


def _dump(state):
    return json.dumps(state, ensure_ascii=False, allow_nan=False, separators=(',', ':'))


def _newer(schema):
    if type(schema) is not int or schema > SCHEMA: raise Refused('This project was made by a newer version of DENBOX AI. It was left as it is.')


def _state(text):
    try: state = json.loads(text); schema = state['schema']
    except (ValueError, TypeError, KeyError, RecursionError): raise Refused('This project cannot be read. It was left as it is.') from None
    _newer(schema)
    if schema < SCHEMA: state = runpy.run_path(str(pathlib.Path(__file__).with_name('linked_core.py')))['migrate'](state)
    return state


def _head(db, pid):
    """The project and its current branch, if it can be worked on: its chat is there and not in the trash, and this version knows its form."""
    row = db.execute('select p.id,p.room,p.schema,p.title,p.branch,p.updated from linked p join rooms r on r.id=p.room where p.id=? and r.trashed=0', (pid,)).fetchone()
    if not row: raise Refused('That project is no longer available.')
    _newer(row[2])
    branch = db.execute('select id,name,head,redo,forked from linked_branches where id=? and project=?', (row[4], pid)).fetchone()
    if not branch: raise Refused('This project cannot be read. It was left as it is.')
    return dict(zip(('id', 'room', 'schema', 'title', 'branch', 'updated'), row)), dict(zip(('id', 'name', 'head', 'redo', 'forked'), branch))


def _at(db, pid, base):
    """The same, for a change that was made while looking at revision `base`."""
    project, branch = _head(db, pid)
    if base != branch['head']: raise Conflict('The project has changed since this was shown. Nothing was changed.')
    return project, branch


def _revision(db, pid, rev):
    row = db.execute('select id,parent,kind,state from linked_revisions where id=? and project=?', (rev, pid)).fetchone()
    if not row: raise Refused('That point in the history of the project is not there.')
    return row


def _add(db, pid, parent, kind, state):
    return db.execute('insert into linked_revisions(project,parent,at,kind,state) values(?,?,?,?,?)', (pid, parent, time.time(), kind, _dump(state))).lastrowid


def _move(db, pid, branch, head, redo):
    db.execute('update linked_branches set head=?,redo=? where id=?', (head, json.dumps(redo), branch))
    db.execute('update linked set schema=?,updated=? where id=?', (SCHEMA, time.time(), pid))
    _titled(db, pid)


def _sourced(db, pid, state, sources):
    """Stores new source texts, and returns a copy of the state that points at them. A row is never changed afterwards."""
    state = dict(state, sources=dict(state.get('sources') or {}))
    for s in sources:
        name = str(s['name']).replace('\\', '/').rsplit('/', 1)[-1]   # never a path
        digest = s.get('sha256') or hashlib.sha256(s['text'].encode('utf-8', 'replace')).hexdigest()   # of the file's bytes, if the caller had them
        row = db.execute('insert into linked_sources(project,key,name,ext,sha256,body,added) values(?,?,?,?,?,?,?)', (pid, s['key'], name, s['ext'], digest, s['text'], time.time())).lastrowid
        state['sources'][s['key']] = dict(row=row)
    if any(p.get('row') == 0 for p in state['sources'].values()): raise Refused('The text of a source is missing. Nothing was saved.')   # 0: not stored yet (linked_core.py)
    return state


def _titled(db, pid):
    """The project is listed under the title that its current branch gives it."""
    row = db.execute('select r.state from linked p join linked_branches b on b.id=p.branch join linked_revisions r on r.id=b.head where p.id=?', (pid,)).fetchone()
    title = next((f.get('value') for f in (json.loads(row[0]).get('fields') or {}).values() if f.get('role') == 'title'), None) if row else None
    if title: db.execute('update linked set title=? where id=?', (title[:60], pid))


def create(db, room, title, state, sources=()):
    with _write(db):
        _newer(state.get('schema'))
        chat = db.execute('select temp from rooms where id=? and trashed=0', (room,)).fetchone()
        if not chat: raise Refused('That conversation is no longer available.')
        if chat[0]: raise Refused('A temporary chat cannot hold a project.')   # it is in no backup, and backup.py does not take projects out of one
        pid = db.execute('insert into linked(room,schema,title,branch,updated) values(?,?,?,0,?)', (room, SCHEMA, title, time.time())).lastrowid
        rev = _add(db, pid, None, 'create', _sourced(db, pid, state, sources))
        branch = db.execute('insert into linked_branches(project,name,head) values(?,?,?)', (pid, 'Main', rev)).lastrowid
        db.execute('update linked set branch=? where id=?', (branch, pid))
    return pid


def projects(db, room):
    return [dict(id=i, title=t, updated=u) for i, t, u in db.execute(
        'select p.id,p.title,p.updated from linked p join rooms r on r.id=p.room where p.room=? and r.trashed=0 order by p.updated desc,p.id desc', (room,))]


def branches(db, pid):
    return [dict(id=i, name=n, head=h) for i, n, h in db.execute('select id,name,head from linked_branches where project=? order by id', (pid,))]


def sources_of(db, pid, state):
    """The source texts that a state points at."""
    sources = {}
    for key, pointer in (state.get('sources') or {}).items():
        row = db.execute('select name,ext,sha256,body from linked_sources where id=? and project=? and key=?', (pointer.get('row'), pid, key)).fetchone()
        if row: sources[key] = dict(key=key, name=row[0], ext=row[1], sha256=row[2], text=row[3], row=pointer['row'])
    return sources


def load(db, pid):
    """(project, branch, state, sources). branch also says what undo and redo can do; sources are those that the state points at."""
    project, branch = _head(db, pid)
    _, parent, _, text = _revision(db, pid, branch['head'])
    state = _state(text)
    sources = sources_of(db, pid, state)
    redo = json.loads(branch['redo'] or '[]')
    return project, dict(branch, redo=redo, can_undo=parent is not None and parent != branch['forked'], can_redo=bool(redo)), state, sources


def read(db, pid, rev):
    _head(db, pid)
    return _state(_revision(db, pid, rev)[3])


def next_field(db, pid):
    """The first number that no field of the project had, in any branch or in what was undone. Two branches never use one number for two things."""
    row = db.execute("select max(json_extract(state,'$.next.f')) from linked_revisions where project=? and json_valid(state)", (pid,)).fetchone()
    return row[0] if type(row[0]) is int else 1


def before(db, pid, key):
    """The text a source had before it was removed on the current branch, or None."""
    rev = _head(db, pid)[1]['head']
    while rev is not None:
        _, rev, _, text = _revision(db, pid, rev)
        row = (_state(text).get('sources', {}).get(key) or {}).get('row')
        if row: found = db.execute('select body from linked_sources where id=? and project=? and key=?', (row, pid, key)).fetchone(); return found and found[0]


def past(db, pid, most):
    """The states that the current branch went through, newest first, each with its sources and when it differs from the one after it: at most `most` of the last 400 changes.
    (rev, kind, at, label, state, sources). Only reads."""
    rev, seen, out = _head(db, pid)[1]['head'], None, []
    for _ in range(400):
        row = db.execute('select id,parent,kind,at,label,named,state from linked_revisions where id=? and project=?', (rev, pid)).fetchone()
        if not row: break
        if row[6] != seen or row[5]:   # a restored or named state is there once, under its own name
            if row[6] == seen: out.pop()
            state = _state(row[6]); out.append((row[0], row[2], row[3], row[4] if row[5] else '', state, sources_of(db, pid, state))); seen = row[6]
        if row[1] is None or len(out) > most: break
        rev = row[1]
    return out[:most]


def commit(db, pid, base, state, kind, sources=()):
    with _write(db):
        _newer(state.get('schema'))
        _, branch = _at(db, pid, base)
        rev = _add(db, pid, base, kind, _sourced(db, pid, state, sources))
        _move(db, pid, branch['id'], rev, [])
    return rev


def undo(db, pid, base):
    """The new head, or None if there is nothing to undo. A branch does not go back past its own first revision."""
    with _write(db):
        _, branch = _at(db, pid, base)
        parent = _revision(db, pid, base)[1]
        if parent is None or parent == branch['forked']: return None
        _move(db, pid, branch['id'], parent, [*json.loads(branch['redo'] or '[]'), base])
    return parent


def redo(db, pid, base):
    with _write(db):
        _, branch = _at(db, pid, base)
        later = json.loads(branch['redo'] or '[]')
        if not later: return None
        head = later.pop()
        _revision(db, pid, head)
        _move(db, pid, branch['id'], head, later)
    return head


def checkpoint(db, pid, base, label):
    """The revision that has the name now. One that has another name keeps it: the same state is saved beside it, with the same one before it,
    so that undo does not stop at a step without a change."""
    label = str(label).strip()[:80]
    with _write(db):
        _, branch = _at(db, pid, base); rev = base
        parent, kind, named, old = db.execute('select parent,kind,named,label from linked_revisions where id=?', (base,)).fetchone()
        if named and old != label:
            rev = _add(db, pid, parent, kind, _state(_revision(db, pid, base)[3]))
            _move(db, pid, branch['id'], rev, json.loads(branch['redo'] or '[]'))
        db.execute('update linked_revisions set named=1,label=? where id=?', (label, rev))
    return rev


def checkpoints(db, pid):
    _head(db, pid)
    return [dict(rev=i, label=label, kind=kind, at=at) for i, label, kind, at in db.execute(
        'select id,label,kind,at from linked_revisions where project=? and named=1 order by id desc', (pid,))]


def restore(db, pid, base, rev):
    """A checkpoint's state as a new revision: what came after it stays in the history."""
    with _write(db):
        _, branch = _at(db, pid, base)
        new = _add(db, pid, base, 'restore', _state(_revision(db, pid, rev)[3]))
        _move(db, pid, branch['id'], new, [])
    return new


def branch(db, pid, base, name, state=None):
    """A new branch from the current head, with `state` if it starts with changes; it becomes the current one."""
    with _write(db):
        _at(db, pid, base)
        if state is not None: _newer(state.get('schema'))
        first = _add(db, pid, base, 'branch', _state(_revision(db, pid, base)[3]) if state is None else state)
        new = db.execute('insert into linked_branches(project,name,head,forked) values(?,?,?,?)', (pid, str(name).strip()[:64] or 'What if', first, base)).lastrowid
        db.execute('update linked set branch=?,schema=?,updated=? where id=?', (new, SCHEMA, time.time(), pid)); _titled(db, pid)
    return new


def switch(db, pid, which):
    with _write(db):
        _head(db, pid)
        if not db.execute('select 1 from linked_branches where id=? and project=?', (which, pid)).fetchone(): raise Refused('That branch is not there.')
        db.execute('update linked set branch=?,updated=? where id=?', (which, time.time(), pid)); _titled(db, pid)


def _branch(db, pid, which):
    _head(db, pid); found = branches(db, pid); b = next((b for b in found if b['id'] == which), None)
    if not b: raise Refused('That branch is not there.')
    return b, found[0]['id'] == which


def rename_branch(db, pid, which, name):
    with _write(db):
        _branch(db, pid, which)
        db.execute('update linked_branches set name=? where id=?', (str(name).strip()[:64] or 'What if', which))


def delete_branch(db, pid, which):
    """Takes a branch away. Its revisions stay in the project until that is deleted: a branch made from it may stand on them."""
    with _write(db):
        _, first = _branch(db, pid, which)
        if first: raise Refused('The main plan cannot be deleted.')
        if _head(db, pid)[1]['id'] == which: raise Refused('This branch is open. Open another one first.')
        db.execute('delete from linked_branches where id=? and project=?', (which, pid))


def adopt(db, pid, base, which):
    """What another branch shows now, as a new revision of the one that is open: undo takes it back."""
    with _write(db):
        _, branch = _at(db, pid, base); other, _ = _branch(db, pid, which)
        if other['id'] == branch['id']: raise Refused('That branch is open already.')
        new = _add(db, pid, base, 'adopt', _state(_revision(db, pid, other['head'])[3])); _move(db, pid, branch['id'], new, [])
    return new


def _drop(db, where, value):
    for table in ('linked_branches', 'linked_revisions', 'linked_sources'):
        db.execute('delete from %s where project in (select id from linked where %s=?)' % (table, where), (value,))
    db.execute('delete from linked where %s=?' % where, (value,))


def delete(db, pid):
    with _write(db):
        _head(db, pid)
        _drop(db, 'id', pid)


def delete_rooms(db, rooms):
    """Removes the projects of these chats. It does not commit: they go in the same commit as their chats (Store.purge)."""
    for room in rooms: _drop(db, 'room', room)
