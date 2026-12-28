"""What is DENBOX AI's own: the names it gives to files, and the parts of its databases.

Every file name that comes out of a database is compared with the forms below before it becomes a path. The parts of a restored database are compared word for word
with those that the app writes. After a restore, everything that a person switches on is off."""
import json, re, sqlite3, time, unicodedata

NAMES = dict(chat=re.compile(r'Harbor-[0-9]{1,18}(\.[A-Za-z0-9]{1,12}){1,3}'),                          # artifacts/
             knowledge=re.compile(r'[0-9a-f]{24}\.(pdf|docx|txt|md|csv|pptx|xlsx|png|jpg|jpeg)'),       # knowledge/originals/
             plugin=re.compile(r'\w[\w-]{0,79}(@[0-9]{1,24})?'),                                        # plugins/
             case=re.compile(r'cases/([0-9]{1,18})/originals/D[0-9]{1,9}-[0-9a-f]{12}(\.[^/\x00-\x1f]{1,40})?'))


def name(kind, value, case=None):
    """Whether this is a name the app gives to a file of that kind. Every path made from the history or from a list in a database asks here first."""
    found = isinstance(value, str) and NAMES[kind].fullmatch(value)
    return bool(found) and (case is None or found[1] == str(case))


# Where else the number of a row stands: {table: ((table, column), ...)}
REMEMBERED = dict(turns=(('feedback', 'turn'),), rooms=(('turns', 'room'), ('staged', 'room'), ('schedules', 'room'), ('rooms', 'parent')), assistants=(('rooms', 'assistant'),), docs=(('chunks', 'doc'),))
LIMIT = 10 ** 12   # nobody makes that many. A number from here on was not given by the app, and does not count


def after(used, limit=LIMIT):
    """The number behind the highest one in use, or behind the next one if that is not free."""
    used = {n for n in used if type(n) is int and 0 < n < limit}
    return max((n + 1 for n in used if n + 1 < limit and n + 1 not in used), default=1)


def _places(db, table): return [(t, c) for t, c in ((table, 'id'), *REMEMBERED.get(table, ())) if c in {r[1] for r in db.execute('pragma table_info(%s)' % t)}]
def _key(table): return 'lastturn' if table == 'turns' else 'last.' + table


def highest(db, table, above=0):
    """The highest number that a row of this table ever had. SQLite gives it out again when the row is gone, but a task may still know its chat by it, or an assistant
    its document. So it is kept in the settings of the database. above: it is at least this one, because something outside of this database knows it."""
    was = db.execute('select v from settings where k=?', (_key(table),)).fetchone(); found = [0, above, was and was[0]]
    found += [db.execute("select max({0}) from {1} where typeof({0})='integer' and {0}<?".format(c, t), (LIMIT,)).fetchone()[0] for t, c in _places(db, table)]
    top = str(max(int(n) for n in found if re.fullmatch('[0-9]{1,12}', str(n))))
    if not was or was[0] != top: db.execute('insert or replace into settings values(?,?)', (_key(table), top))
    return int(top)


def number(db, table, also=lambda: ()):
    """The number for a new row of this table. No row had it before. also: the numbers that stand in the names of files."""
    new = highest(db, table) + 1
    if new == LIMIT: new = after([*also(), *(n for t, c in _places(db, table) for n, in db.execute('select %s from %s' % (c, t)))])   # only a database from outside gets here
    db.execute('insert or replace into settings values(?,?)', (_key(table), str(new)))
    return new


def counted(db, **above):
    """The same for the tables in which SQLite counts by itself (autoincrement). It stops at its highest number, so a row far too high gets another number.
    above: {table: the numbers that stand somewhere else, as in the names of files}."""
    limit = LIMIT // 2   # from here SQLite can go on for ever
    for table in {n for n, in db.execute('select name from sqlite_sequence')} | {*above}:
        known = ('table', table) in PARTS[0] and db.execute('pragma table_info(%s)' % table).fetchone()   # the agent makes its tables later
        ids = {n for n, in db.execute('select id from ' + table)} if known else set()
        for i in sorted(n for n in ids if not 0 < n < limit):
            new = after(ids, limit); db.execute('update %s set id=? where id=?' % table, (new, i)); ids = ids - {i} | {new}
        was = [n for n, in db.execute('select seq from sqlite_sequence where name=?', (table,))]
        seq = max((n for n in (*above.get(table, ()), *was, *ids) if type(n) is int and 0 < n < limit), default=0)
        if was != [seq]: db.execute('delete from sqlite_sequence where name=?', (table,)); db.execute('insert into sqlite_sequence values(?,?)', (table, seq))


def git(part):
    """Whether this part of a path is a Git folder, in whatever spelling."""
    return ''.join(c for c in unicodedata.normalize('NFKC', part) if unicodedata.category(c) != 'Cf').casefold().rstrip('. ') == '.git'


# Every part of the three databases, word for word as the versions since 0.16.0 write it, and as the next one does, so that going back to this one keeps it.
# "+" are the columns that an update adds: SQLite puts them behind the others, in the order in which they came.
MADE = """
CREATE TABLE turns(id integer primary key, question text,response text,files text)
+ room integer default 1, slot integer, active integer default 1, kind text default '', stats text default '', attached text default '[]', extract text default '', partial text, pick text default '', known integer default 0
CREATE TABLE rooms(id integer primary key,title text,project text default '',pin integer default 0,archive integer default 0,instructions text default '')
+ fav integer default 0, temp integer default 0, trashed real default 0, updated real default 0, draft text default '', parent integer, assistant integer, character text default '', local text default '', waiting text default ''
CREATE TABLE settings(k text primary key,v text)
CREATE TABLE prompts(id integer primary key,title text,text text)
CREATE TABLE prompt_history(id integer primary key autoincrement,prompt integer,title text,text text,saved real)
CREATE TABLE memory(id integer primary key,project text default '',text text,active integer default 1)
CREATE TABLE staged(id text primary key,room integer,card text,created real)
CREATE TABLE feedback(turn integer primary key,vote integer,at real)
CREATE TABLE assistants(id integer primary key,name text,instructions text default '',docs text default '[]',updated real)
CREATE TABLE folders(path text primary key,opened real default 0,trusted int default 0,state text default "{}")
CREATE TABLE links(id integer primary key,name text unique collate nocase,kind text,target text,env text default '{}',secrets text default '[]',net integer default 0,folder text default 'No',isOn integer default 0,tools text default '[]',tested real,plugin text default '')
+ note text default '[]', scope text default ''
CREATE TABLE tool_log(id integer primary key,at real,link text,tool text,args text,outcome text,ms integer,size integer)
CREATE TABLE plugins(name text primary key,version text,about text,print text,isOn integer default 0,added real)
+ at text default '', place text default ''
CREATE TABLE plugin_versions(id integer primary key,name text,version text,about text,print text,isOn integer,added real,at text,links text,since real)
+ place text default ''
CREATE TABLE skill_use(source text,name text collate nocase,scope text,primary key(source,name))
CREATE TABLE routes(scope text,task text,key text,name text,primary key(scope,task))
CREATE TABLE schedules(id integer primary key,title text,prompt text,every text,start real,next real,active integer default 1,room integer default 0,last real default 0)
CREATE TABLE agent_runs(id integer primary key autoincrement,folder text,task text,mode text,state text,started real,ended real,answer text default "",steps text default "[]",saved text default "[]")
+ chat integer default 0, noted integer default 0
CREATE TABLE agent_kept(id integer primary key autoincrement,name text,mode text,made real,steps text)
CREATE TABLE linked(id integer primary key autoincrement, room integer, schema integer, title text, branch integer, updated real)
CREATE TABLE linked_branches(id integer primary key autoincrement, project integer, name text, head integer, redo text default '[]', forked integer)
CREATE TABLE linked_revisions(id integer primary key autoincrement, project integer, parent integer, at real, kind text, label text default '', named integer default 0, state text)
CREATE TABLE linked_sources(id integer primary key autoincrement, project integer, key text, name text, ext text, sha256 text, body text, added real)
CREATE TABLE scenes(id integer primary key autoincrement, room integer, project integer, schema integer, title text, head integer, updated real)
CREATE TABLE scene_revisions(id integer primary key autoincrement, scene integer, parent integer, at real, kind text, label text default '', named integer default 0, state text)
CREATE TABLE scene_assets(id integer primary key autoincrement, scene integer, sha256 text, size integer, bytes text, added real)
CREATE TABLE sqlite_sequence(name,seq)
CREATE INDEX prompt_revisions on prompt_history(prompt,id)
CREATE INDEX by_room on turns(room,id)
CREATE INDEX by_slot on turns(room,slot,id)
CREATE TRIGGER erase_prompt_revisions after delete on prompts begin delete from prompt_history where prompt=old.id; end
CREATE TRIGGER local_new after insert on rooms when new.project like 'Case: %' begin update rooms set local='case' where id=new.id; end
CREATE TRIGGER local_case after update of project on rooms when new.project like 'Case: %' begin update rooms set local='case' where id=new.id; end
CREATE TRIGGER local_agent after insert on turns when new.kind='agent' begin update rooms set local='agent' where id=new.room and local=''; end
CREATE TRIGGER local_agent_mended after insert on turns when new.kind='agent' begin update rooms set local='mended agent' where id=new.room and local='mended'; end
CREATE TRIGGER local_branch after insert on rooms when new.parent is not null and new.local='' begin update rooms set local=coalesce((select local from rooms where id=new.parent),'') where id=new.id; end

CREATE TABLE cases(id integer primary key, name text unique not null, created real)
CREATE TABLE documents(id integer primary key, case_id integer not null, label text, filename text, sha256 text, bytes integer, category text, pages integer, added real, stored text, note text default '', facts_version text default '', unique(case_id, sha256))
CREATE TABLE passages(id integer primary key, doc_id integer not null, page integer, para integer, text text)
CREATE TABLE facts(id integer primary key, case_id integer, doc_id integer, passage_id integer, quote text, type text, date text, place text, actor text, summary text, extractor text)
CREATE TABLE analyses(id integer primary key, case_id integer, kind text, created real, input_hash text, result text)
CREATE TABLE settings(case_id integer, key text, value text, primary key(case_id, key))
CREATE TABLE audit(id integer primary key, case_id integer, at real, event text, detail text)
CREATE INDEX passages_by_doc on passages(doc_id, page, para)
CREATE VIRTUAL TABLE passage_index using fts5(text, content='passages', content_rowid='id')
CREATE TABLE 'passage_index_data'(id INTEGER PRIMARY KEY, block BLOB)
CREATE TABLE 'passage_index_idx'(segid, term, pgno, PRIMARY KEY(segid, term)) WITHOUT ROWID
CREATE TABLE 'passage_index_docsize'(id INTEGER PRIMARY KEY, sz BLOB)
CREATE TABLE 'passage_index_config'(k PRIMARY KEY, v) WITHOUT ROWID

CREATE TABLE docs(id integer primary key, name text, sha256 text unique, bytes integer, ext text, pages integer, passages integer, added real, stored text, note text default '', meaning integer default 1)
+ same integer
CREATE TABLE chunks(id integer primary key, doc integer, page integer, n integer, text text)
CREATE TABLE places(chunk integer primary key, line integer)
CREATE TABLE sentences(chunk integer, vec blob)
CREATE TABLE settings(k text primary key, v blob)
CREATE INDEX sentences_by_chunk on sentences(chunk)
CREATE INDEX chunks_by_doc on chunks(doc, page, n)
CREATE VIRTUAL TABLE chunk_index using fts5(text, tokenize='porter unicode61 remove_diacritics 2')
CREATE TABLE 'chunk_index_data'(id INTEGER PRIMARY KEY, block BLOB)
CREATE TABLE 'chunk_index_idx'(segid, term, pgno, PRIMARY KEY(segid, term)) WITHOUT ROWID
CREATE TABLE 'chunk_index_content'(id INTEGER PRIMARY KEY, c0)
CREATE TABLE 'chunk_index_docsize'(id INTEGER PRIMARY KEY, sz BLOB)
CREATE TABLE 'chunk_index_config'(k PRIMARY KEY, v) WITHOUT ROWID
"""
HEAD = re.compile(r"CREATE (?:VIRTUAL )?(TABLE|INDEX|TRIGGER) '?(\w+)")
PARTS = []   # for each database: {(kind, name): (text, columns that may follow)}
for block in MADE.strip().split('\n\n'):
    PARTS.append({})
    for line in block.split('\n'):
        if line[0] == '+': PARTS[-1][at] = (PARTS[-1][at][0], line[2:].split(', '))
        else: at = HEAD.match(line).groups(); at = at[0].lower(), at[1]; PARTS[-1][at] = (line, [])
# What is off after a restore, for each database: {table: changes}
SWITCHES = [dict(folders=('trusted=0', 'opened=case when opened>0 then -1.0/opened else opened end'),   # below 0: listed in the same order, but not opened by itself
                 links=('isOn=0', 'tested=null', "tools='[]'"), plugins=('isOn=0',), skill_use=("scope='new'",), schedules=('active=0',),
                 agent_runs=("saved='[]'", "state=case state when 'running' then 'interrupted' else state end"),   # its undo copies are not in a backup
                 settings=("v='0' where +k in ('cloud.consent','perflimiter')", "v='' where +k in ('search.service','search.address')")),
            dict(settings=("value='off' where +key='online_research'",)), {}]


def plain(text):
    """The text without what makes no difference: the spaces outside quotes. Only what SQLite takes for a space counts as one."""
    return ''.join(p if i % 2 else re.sub(' ?([(),]) ?', r'\1', re.sub('[ \t\r\n]+', ' ', p)) for i, p in enumerate(re.split(r"""('[^']*'|"[^"]*")""", text)))


def known(part, kind, label, text):
    """Whether the app wrote this part: the first text word for word, then only columns that an update adds, each once."""
    if text is None: return kind == 'index' and str(label).startswith('sqlite_autoindex_')   # SQLite's own, for "unique" and "primary key"
    first, more = part.get((kind, label), ('', ()))
    if not first or not isinstance(text, str): return False
    text, first = plain(text), plain(first); more = [plain(c) for c in more]
    if text == first: return True
    end = first[:-1]; added = text[len(end) + 1:-1].split(',')
    return bool(more) and text.startswith(end + ',') and text.endswith(')') and set(added) <= set(more) and len(set(added)) == len(added)


# SQLite names the part that it cannot read, and Python stumbles over a name that is no text, with an error that is not one of sqlite3. It is damage like any other.
TORN = 'malformed database schema (a name in it is not text)'


def foreign(db, which=0):
    """The parts of this database that are not word for word the app's own: [(row, kind, name, text)]. which: 0 history, 1 cases, 2 knowledge."""
    try: code = db.execute('pragma encoding').fetchone()[0]
    except UnicodeDecodeError: raise sqlite3.DatabaseError(TORN) from None
    said = lambda v: v if v is None else v.decode(code, 'replace')
    rows = db.execute('select typeof(type)||typeof(name)||typeof(sql),rowid,cast(type as blob),cast(name as blob),cast(sql as blob) from sqlite_master').fetchall()
    return [r for form, r in ((form, (n, *map(said, v))) for form, n, *v in rows) if form not in ('texttexttext', 'texttextnull') or not known(PARTS[which], *r[1:])]


def read(text, kind):
    """What a stored value says, or an empty one if it cannot be read: one such value must not hold up the rest."""
    try: v = json.loads(text)
    except (ValueError, TypeError, RecursionError): v = None
    return v if isinstance(v, kind) else kind()


def apart(db, other):
    """Passwords and the private folder of a connection belong to its number. A connection in db whose number belongs to another one in `other` gets a new number.
    `other` is the history these passwords were entered in, or None if it cannot be read: then every connection gets one."""
    def every(d):                                         # (number, what it stands for, where it is)
        have = lambda t: d.execute('pragma table_info(%s)' % t).fetchone(); same = lambda k, t, e: json.dumps([k, read(t, object), read(e, dict)], sort_keys=True, default=str)
        for i, k, t, e in d.execute('select id,kind,target,env from links').fetchall() if have('links') else (): yield i, same(k, t, e), None
        for row, links in d.execute('select rowid,links from plugin_versions').fetchall() if have('plugin_versions') else ():
            for l in read(links, list):
                if isinstance(l, dict) and type(l.get('id')) is int: yield l['id'], same(l.get('kind'), l.get('target'), l.get('env')), row
    was, db.text_factory = db.text_factory, lambda b: b.decode('utf-8', 'replace')
    try:
        mine, seen = {}, {}
        try:
            for i, what, _ in every(other) if other else (): mine.setdefault(i, set()).add(what)
        except sqlite3.Error: other = None
        all_ = list(every(db)); free = max([int(time.time()), *(i for i in (*mine, *(i for i, _, _ in all_)) if i < 2 ** 52)])
        for i, what, row in all_:
            if other and 0 < i < 2 ** 52 and mine.get(i, {what}) == {what} == {seen.setdefault(i, what)}: continue
            free += 1
            if row is None: db.execute('update links set id=? where id=?', (free, i)); continue
            links = read(db.execute('select links from plugin_versions where rowid=?', (row,)).fetchone()[0], list)
            for l in links:
                if isinstance(l, dict) and l.get('id') == i: l['id'] = free; break
            db.execute('update plugin_versions set links=? where rowid=?', (json.dumps(links), row))
        db.commit()
    finally: db.text_factory = was


def whole(l):
    """Whether a connection, as it stands in the database, has the form that the app gives it. One that has not is shown as damaged and can only be removed."""
    try:
        target, env, secrets, tools, note = (json.loads(l.get(k) or '[]') for k in ('target', 'env', 'secrets', 'tools', 'note')); scope = l.get('scope') or ''; words = lambda v: type(v) is list and all(isinstance(x, str) for x in v)
        return (isinstance(l['name'], str) and type(l['id']) is int and (l['kind'] == 'program' and words(target) or l['kind'] == 'web' and isinstance(target, str)) and type(env) is dict and words(secrets)
                and type(tools) is list and all(type(t) is dict and {'name', 'about', 'schema', 'hash'} <= t.keys() for t in tools) and type(note) is list and (scope in ('', 'new') or words(json.loads(scope))))
    except (ValueError, TypeError, RecursionError, KeyError): return False


def places(db, which=0):
    """Every value that becomes a place on the disk later has the form that the app gives it, or it goes. A document whose file has another name counts as missing,
    and comes back when the person adds the file again. A plugin with such a name was never added here."""
    have = lambda t: db.execute('pragma table_info(%s)' % t).fetchone()
    column = lambda t, c: c in {r[1] for r in db.execute('pragma table_info(%s)' % t)}
    if which == 0:
        for t in ('plugins', 'plugin_versions'):
            if not have(t): continue
            at = 'at' if column(t, 'at') else "''"
            bad = [(i,) for i, n, f in db.execute('select rowid,name,%s from %s' % (at, t)).fetchall() if not name('plugin', n) or f != '' and not name('plugin', f)]
            db.executemany('delete from %s where rowid=?' % t, bad)
        if have('plugin_versions'):   # an earlier version of a plugin keeps its connections as text, with their numbers and switches
            for i, links in db.execute('select rowid,links from plugin_versions').fetchall():
                db.execute('update plugin_versions set isOn=0,links=? where rowid=?', (json.dumps([dict(l, isOn=0, tested=None, tools='[]') for l in read(links, list) if isinstance(l, dict) and type(l.get('id')) is int]), i))
    if which == 1 and have('documents'):
        db.executemany("update documents set stored='' where rowid=?", [(i,) for i, c, s in db.execute('select rowid,case_id,stored from documents').fetchall() if not name('case', s, c)])
    if which == 2 and have('docs'):
        db.executemany("update docs set stored='' where rowid=?", [(i,) for i, s in db.execute('select rowid,stored from docs').fetchall() if not name('knowledge', s)])


def quiet(db, which=0, strict=False, mended=False):
    """Switches off what a person switches on. Chats, files, notes and lists stay. strict: an index that cannot be made again is an error.
    mended: a history that was put together again on this Mac (rescue.py). The copies for Undo are still beside it, so what is noted about tasks of the agent stays."""
    try: db.execute('reindex')                            # an index can say something else than its table
    except sqlite3.Error as e:
        if strict or not isinstance(e, sqlite3.IntegrityError) and 'malformed' not in str(e): raise   # held by another program, disk full: not done, so not to be taken as done
    for table, changes in SWITCHES[which].items():
        if db.execute('pragma table_info(%s)' % table).fetchone() and not (mended and table == 'agent_runs'):
            for change in changes: db.execute('update %s set %s' % (table, change))
    db.commit()                                           # they are off, whatever stands in the values below
    was, db.text_factory = db.text_factory, lambda b: b.decode('utf-8', 'replace')
    try: places(db, which)
    finally: db.text_factory = was
    if not which and 'waiting' in {r[1] for r in db.execute('pragma table_info(rooms)')}:   # a question that waits is not asked, and nothing is downloaded for it, before the person presses the button beside it
        for i, v in db.execute("select rowid,cast(waiting as blob) from rooms where waiting<>''").fetchall():
            v = read(v, dict); v = json.dumps(dict(v, why=('Your chat history was put together again.' if mended else 'It came back with a backup.') + ' “Send now” asks it.')) if v else ''
            db.execute('update rooms set waiting=? where rowid=?', (v, i))
    if not which:                                         # a skill without a row is off, too: this one stands for all of them (see Extend.skills)
        db.execute('create table if not exists skill_use(source text,name text collate nocase,scope text,primary key(source,name))')
        db.execute("insert or replace into skill_use values('','*','new')")
    db.commit()


def textual(db):
    """A value in a text column of the history that is not text becomes text: the app reads these as text and hands them to the window."""
    for table, in db.execute("select name from sqlite_master where type='table'").fetchall():
        if ('table', table) not in PARTS[0]: continue
        for column in [c[1] for c in db.execute('pragma table_info(%s)' % table) if c[2].lower() == 'text']:
            db.execute("update {0} set {1}=cast({1} as text) where typeof({1})='blob'".format(table, column))
    db.commit()


def clean(db, which=0, copy=False):
    """Puts a database in use in order: only the app's own triggers, views and indexes stay, tables with switches are as the app makes them, and if something had
    to be done, the switches are off. Tables that the app does not know stay; it does not use them. True if something was done.
    copy: for the copy that goes into a backup. All its tables are then as the app makes them, and a row that does not fit is an error."""
    found = foreign(db, which); done = []
    acts = [r for r in found if re.match(r'CREATE (TEMP |TEMPORARY )?(TRIGGER|VIEW)\b', re.sub(r'(/\*.*?\*/|--[^\n]*\n|\s)+', ' ', r[3] or ''), re.I | re.S)]
    odd = [r for r in found if r not in acts and '\ufffd' in (r[2] or '') and (r[1] == 'index' or copy)]   # a name that is no text: it cannot be dropped by name
    if acts or odd:
        db.execute('pragma writable_schema=on'); db.executemany('delete from sqlite_master where rowid=?1 or type=\'index\' and tbl_name=(select name from sqlite_master where rowid=?1 and type=\'table\')', [r[:1] for r in acts + odd]); db.commit(); db.execute('pragma writable_schema=reset')
        if odd: db.execute('vacuum')                      # gives back their room
        acts += odd
    if copy and found:                                    # the app makes these again when it opens the history
        for kind, label in db.execute("select type,name from sqlite_master where type='trigger' or type='index' and sql is not null").fetchall(): db.execute('drop %s "%s"' % (kind, label.replace('"', '""')))
        found = foreign(db, which); done += acts; acts = []
    for r in found:
        kind, label = r[1], (r[2] or '').lower()
        if r in acts: done.append(r)
        elif kind == 'index': db.execute('drop index "%s"' % r[2].replace('"', '""')); done.append(r)
        elif label in SWITCHES[which] or copy and PARTS[which].get(('table', label), ('CREATE VIRTUAL',))[0].startswith('CREATE TABLE ' + label):
            first, more = PARTS[which]['table', label]; have = {c[1].lower() for c in db.execute('pragma table_info(%s)' % label)}
            new = first[:-1] + ''.join(', ' + c for c in more if c.split()[0].lower() in have) + ')'
            try:
                count = db.execute('select count(*) from %s' % label).fetchone(); db.execute('alter table %s rename to denbox_old' % label); db.execute(new)
                both = ','.join(c[1] for c in db.execute('pragma table_info(%s)' % label) if c[1].lower() in have)
                if both: db.execute('insert or ignore into %s(%s) select %s from denbox_old' % (label, both, both))
                db.execute('drop table denbox_old')
                if copy and count != db.execute('select count(*) from %s' % label).fetchone(): raise sqlite3.IntegrityError('a row of %s does not fit' % label)
            except sqlite3.Error:   # it cannot be read: the app opens with an empty list
                if copy: raise
                db.rollback(); db.execute('drop table if exists denbox_old'); db.execute('drop table if exists %s' % label); db.execute(new)
            db.commit(); done.append(r)
        elif copy and ('table', label) not in PARTS[which]: db.execute('drop table if exists "%s"' % r[2].replace('"', '""')); done.append(r)
    if done: quiet(db, which)
    return bool(done)
