"""Which model answers a message: the one chosen for this message only, else the one of its project, else the one for all projects, else the usual one of
Preferences, Model. The table `routes` and the column `pick` are those of the Mac app (routing.py there), so the choices come along in a backup.

A model of the Mac is often not on this PC. Then the usual model answers in its place, and the answer names both (`instead`). Only a model that runs on this
PC steps in: nothing goes to another program or to the cloud because of a choice that named a model of the app itself."""
TASK = 'chat'   # the Mac also has models for messages with documents and for coding. Windows has neither yet; such choices stay in the table untouched
KEEP = ('key', 'runtime', 'address', 'repo', 'model', 'variant', 'kind', 'commit')   # what the page needs to name a model


def rows(db):
    """{project, or '' for all: (key, name)}. The table comes with the first choice, so that history without one stays as it is."""
    there = db.execute("select 1 from sqlite_master where type='table' and name='routes'").fetchone()
    return {s: (k, n) for s, k, n in db.execute('select scope,key,name from routes where task=? order by scope', (TASK,))} if there else {}


def called(m): return str(m.get('repo') or m.get('model') or '').split('/')[-1] + (f' · {m["variant"]}' if m.get('variant') else '')   # as the page does it


def named(key): return str(key).split('@')[0].replace('__', '/').split('/')[-1][:80]   # a model that is not here


def ready(v): return {m['key']: m for m in v['installed'] if m.get('state') == 'READY'}


def where(scope): return f'the project “{scope}”' if scope else 'all projects'


def picked(db, turn): return (db.execute('select pick from turns where id=?', (turn,)).fetchone() or [''])[0] or '' if turn else ''


def decide(db, room, v, once=None, turn=None):
    """The model for one message. `v`: the list of models. `once`: a model for this message only, '' for the usual one, None for the one that the message
    `turn` had. Gives `key` and `name` of the model that answers, or `why` nothing can be asked. `wanted`: the key that belongs to the message."""
    have, usual, had = ready(v), v['active'] or {}, picked(db, turn)
    key, source, about, name = had if once is None else once, 'once', 'only for this message', ''
    if not key:
        scope, chosen = (db.execute('select project from rooms where id=?', (room,)).fetchone() or [''])[0] or '', rows(db)
        if (at := scope if scope in chosen else '') in chosen: (key, name), source, about = chosen[at], 'project' if at else 'task', 'chosen for ' + where(at)
    out = dict(key=usual.get('key') or '', name=called(usual), source='app', about='', why='', instead='', wanted='', model=usual or None)
    if not key: return out
    out |= dict(source=source, about=about, wanted=key if source == 'once' else '')
    if m := have.get(key): return out | dict(key=key, name=called(m), model=m)
    if key == out['key']: return out   # the usual model, in another program or in the cloud
    name = name or named(key)
    if source == 'once' and key != had: return out | dict(why=f'“{name}” is not ready on this PC any more, so nothing was asked.', model=None)
    gone = f'“{name}”, {about}, is not ready on this PC'
    if usual and usual['key'] not in have:
        return out | dict(why=f'{gone}, and the usual model is {"in the cloud" if usual["runtime"] == "cloud" else "in another program"}. Nothing was sent. Choose another model ' + ('for this message below the message box.' if source == 'once' else 'there in Preferences, Model, under Models for projects and tasks.'), model=None)
    return out | dict(about=f'instead of “{name}”', instead=gone + '.')


def view(db, room, v):
    """What the page shows before anything is sent (routing.js)."""
    def say(turn=None):
        r = decide(db, room, v, None, turn)
        return dict({k: r[k] for k in ('source', 'about', 'why', 'name')}, key=r['wanted'] or r['key'], fit=None, doubt='', outside='', unproven='', model=r['model'] and {k: r['model'].get(k) for k in KEEP})
    usual = say()
    picks = {i: say(i) for i, in db.execute("select id from turns where room=? and active=1 and pick<>''", (room,)).fetchall()}
    return dict(room=room, plain=TASK, picks=picks, folder=None, away=usual, chat=usual, documents=usual, coding=usual)


def table(db, v):
    """For Preferences: every project, what is chosen there, and the models that can be chosen."""
    have, chosen = ready(v), rows(db)
    names = [p for p, in db.execute("select distinct project from rooms where trashed=0 and project<>'' and project not like 'Case: %' order by project collate nocase")]
    return dict(scopes=[dict(id=s, name=where(s)[4].upper() + where(s)[5:] if s else '', set={TASK: dict(key=chosen[s][0], name=chosen[s][1], bad=chosen[s][0] not in have)} if s in chosen else {}) for s in dict.fromkeys(['', *names, *chosen])],
                models=[dict(key=k, name=called(m), tasks=[TASK]) for k, m in have.items()])


def choose(db, v, scope, task, key):
    """Sets the model of a project, or of all with ''. An empty key takes the choice back. Returns why it could not be done, or ''."""
    if not isinstance(scope, str) or len(scope) > 1100 or task != TASK or not isinstance(key, str): return 'That choice was not understood. Nothing was changed.'
    if key and key not in ready(v): return 'That model is not ready on this PC. Nothing was changed.'
    with db:
        db.execute('create table if not exists routes(scope text,task text,key text,name text,primary key(scope,task))')
        if key: db.execute('insert or replace into routes values(?,?,?,?)', (scope, task, key, called(ready(v)[key])))
        else: db.execute('delete from routes where scope=? and task=?', (scope, task))
    return ''
